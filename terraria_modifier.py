import os
import struct
import tkinter as tk
from tkinter import ttk, messagebox
import shutil
from datetime import datetime

WORLDS_PATH = os.path.expanduser("~/.local/share/Terraria/Worlds")
BACKUP_PATH = os.path.expanduser("~/Desktop")

# --- Funciones de lectura segura ---
def read_7bit_int(f):
    value = 0
    shift = 0
    while True:
        byte = f.read(1)
        if not byte: return None
        b = byte[0]
        value |= (b & 0x7F) << shift
        if not (b & 0x80): break
        shift += 7
    return value

def read_pstring(f):
    try:
        length = read_7bit_int(f)
        if length is None or length > 1000: return None # Safety check: strings too long are suspicious
        return f.read(length).decode('utf-8', errors='ignore')
    except:
        return None

def get_world_info_safe(filepath):
    """
    Intenta leer la información del mundo sin modificar nada.
    Retorna un diccionario con los datos o None si detecta inconsistencias.
    """
    if not os.path.exists(filepath): return None
    
    info = {"path": filepath, "name": "Unknown", "difficulty": 99, "offset": -1}
    
    try:
        with open(filepath, 'rb') as f:
            # 1. Leer puntero a la cabecera (Offset 24 o 26 según versión)
            # Probamos offset 26 primero (Terraria 1.4.4+)
            f.seek(26) 
            header_ptr = struct.unpack('<I', f.read(4))[0]
            
            # Sanity Check: El puntero debe estar dentro del archivo
            f.seek(0, os.SEEK_END)
            file_size = f.tell()
            if header_ptr > file_size or header_ptr < 50:
                return None
            
            # 2. Ir a la cabecera
            f.seek(header_ptr)
            
            # 3. Leer Nombre
            name = read_pstring(f)
            if not name: return None
            info["name"] = name
            
            # 4. Leer Semilla
            seed = read_pstring(f)
            if seed is None: return None
            
            # 5. Calcular Offset de Dificultad
            # Skip: GeneratorVersion(8) + GUID(16) + ID(4) + Rect(16) + Height(4) + Width(4) = 52 bytes
            f.seek(52, os.SEEK_CUR)
            
            diff_offset = f.tell()
            diff_byte = f.read(1)
            
            if not diff_byte: return None
            
            difficulty = diff_byte[0]
            
            # CRITICAL SAFETY CHECK: La dificultad debe ser 0, 1, 2 o 3.
            if difficulty > 3:
                # Si leemos algo raro (ej: 15, 255), NO es la dificultad. Abortamos.
                print(f"ALERTA: Valor de dificultad inválido ({difficulty}) en {name}. Estructura desconocida.")
                return None
            
            info["difficulty"] = difficulty
            info["offset"] = diff_offset
            
            return info
            
    except Exception as e:
        print(f"Error leyendo {os.path.basename(filepath)}: {e}")
        return None

# --- Interfaz Gráfica ---
class TerrariaSafeManager:
    def __init__(self, root):
        self.root = root
        self.root.title("Terraria World Manager (Safe Mode)")
        self.root.geometry("600x500")
        self.root.configure(bg="#222")

        style = ttk.Style()
        style.theme_use('clam')
        
        # Header
        tk.Label(root, text="Terraria World Manager", font=("Arial", 16, "bold"), fg="white", bg="#222").pack(pady=10)
        tk.Label(root, text="Modo Seguro: Solo permite cambios si detecta la estructura correcta.", font=("Arial", 9), fg="#aaa", bg="#222").pack()

        # Listbox
        self.listbox = tk.Listbox(root, width=70, height=12, font=("Consolas", 10), bg="#333", fg="white", selectbackground="#007acc")
        self.listbox.pack(pady=10, padx=20)
        self.listbox.bind('<<ListboxSelect>>', self.on_select)

        # Status
        self.status_var = tk.StringVar(value="Selecciona un mundo...")
        tk.Label(root, textvariable=self.status_var, font=("Arial", 11), fg="#ffd700", bg="#222").pack(pady=5)

        # Buttons
        btn_frame = tk.Frame(root, bg="#222")
        btn_frame.pack(pady=10)
        
        self.btn_classic = tk.Button(btn_frame, text="Set Classic", command=lambda: self.change_difficulty(0), state="disabled", bg="#444", fg="white")
        self.btn_classic.grid(row=0, column=0, padx=5)
        
        self.btn_expert = tk.Button(btn_frame, text="Set Expert", command=lambda: self.change_difficulty(1), state="disabled", bg="#444", fg="white")
        self.btn_expert.grid(row=0, column=1, padx=5)
        
        self.btn_master = tk.Button(btn_frame, text="Set Master", command=lambda: self.change_difficulty(2), state="disabled", bg="#444", fg="white")
        self.btn_master.grid(row=0, column=2, padx=5)

        tk.Button(root, text="Crear Backup en Escritorio", command=self.manual_backup, bg="#2ecc71", fg="black").pack(pady=10)
        tk.Button(root, text="Recargar Lista", command=self.refresh_list, bg="#3498db", fg="white").pack(pady=5)

        self.loaded_worlds = []
        self.refresh_list()

    def refresh_list(self):
        self.listbox.delete(0, tk.END)
        self.loaded_worlds = []
        
        if not os.path.exists(WORLDS_PATH):
            messagebox.showerror("Error", "No se encontró la carpeta de mundos.")
            return

        for f in sorted(os.listdir(WORLDS_PATH)):
            if f.endswith(".wld") and not f.endswith(".bak"):
                path = os.path.join(WORLDS_PATH, f)
                data = get_world_info_safe(path)
                
                display_text = ""
                if data:
                    diff_map = {0: "Classic", 1: "Expert", 2: "Master", 3: "Journey"}
                    diff_str = diff_map.get(data['difficulty'], "???")
                    display_text = f"✅ {data['name']} ({diff_str}) [{f}]"
                    self.loaded_worlds.append(data)
                else:
                    display_text = f"❌ {f} (Estructura no reconocida/Corrupto)"
                    self.loaded_worlds.append(None) # Marcador de posición
                
                self.listbox.insert(tk.END, display_text)
        
        self.update_buttons(False)

    def on_select(self, event):
        idx = self.listbox.curselection()
        if not idx: return
        
        world = self.loaded_worlds[idx[0]]
        if world:
            self.status_var.set(f"Seleccionado: {world['name']} (Offset: {world['offset']})")
            self.update_buttons(True)
        else:
            self.status_var.set("Este mundo no se puede modificar (Protección activada).")
            self.update_buttons(False)

    def update_buttons(self, enable):
        state = "normal" if enable else "disabled"
        self.btn_classic.config(state=state)
        self.btn_expert.config(state=state)
        self.btn_master.config(state=state)

    def change_difficulty(self, new_diff):
        idx = self.listbox.curselection()
        if not idx: return
        
        world = self.loaded_worlds[idx[0]]
        if not world: return

        try:
            # 1. Crear backup automático temporal por seguridad
            backup_path = world['path'] + ".safe_backup"
            shutil.copy2(world['path'], backup_path)
            
            # 2. Modificar el byte
            with open(world['path'], 'r+b') as f:
                f.seek(world['offset'])
                # Leer una última vez para confirmar
                current = f.read(1)[0]
                if current > 3:
                    raise Exception("El valor cambió inesperadamente antes de escribir. Abortando.")
                
                f.seek(world['offset'])
                f.write(bytes([new_diff]))
            
            messagebox.showinfo("Éxito", f"Dificultad cambiada correctamente.\nBackup interno creado en .safe_backup")
            self.refresh_list()
            
        except Exception as e:
            # Restaurar backup si falla
            if os.path.exists(backup_path):
                shutil.move(backup_path, world['path'])
            messagebox.showerror("Error Crítico", f"Operación abortada: {e}\nSe ha restaurado el archivo original.")

    def manual_backup(self):
        idx = self.listbox.curselection()
        if not idx: return
        
        # Permite backup incluso si la estructura no se reconoce (copia de archivo simple)
        try:
            filename = self.listbox.get(idx[0]).split('[')[-1].replace(']', '')
            path = os.path.join(WORLDS_PATH, filename)
            
            timestamp = datetime.now().strftime("%H%M%S")
            dst = os.path.join(BACKUP_PATH, f"BACKUP_{filename}_{timestamp}")
            shutil.copy2(path, dst)
            messagebox.showinfo("Backup", f"Copia guardada en Escritorio:\n{os.path.basename(dst)}")
        except Exception as e:
            messagebox.showerror("Error", f"No se pudo crear backup: {e}")

if __name__ == "__main__":
    root = tk.Tk()
    app = TerrariaSafeManager(root)
    root.mainloop()
