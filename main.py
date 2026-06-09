import customtkinter as ctk
from tkinter import filedialog, messagebox
import json
import os
import sys
import subprocess
import threading
import datetime
from backup_manager import perform_backup, find_gbak, perform_restore

# Configurações do tema
ctk.set_appearance_mode("Light")  # Modes: "System" (standard), "Dark", "Light"
ctk.set_default_color_theme("blue")  # Themes: "blue" (standard), "green", "dark-blue"

CONFIG_FILE = "config.json"

class BackupApp(ctk.CTk):
    def __init__(self):
        super().__init__()

        self.title("Automatize Backup")
        self.geometry("600x720")
        self.resizable(False, False)

        # Configurar o ícone
        icon_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "backup-do-servidor.ico")
        if os.path.exists(icon_path):
            try:
                self.iconbitmap(icon_path)
            except Exception as e:
                print(f"Erro ao carregar ícone: {e}")

        self.load_config()

        config_gbak = self.config.get("gbak_path", "")
        if not config_gbak or not os.path.exists(config_gbak):
            config_gbak = find_gbak()

        # --- Variáveis ---
        self.db_path_var = ctk.StringVar(value=self.config.get("db_path", ""))
        self.dest_path_var = ctk.StringVar(value=self.config.get("dest_path", ""))
        self.gbak_path_var = ctk.StringVar(value=config_gbak)
        self.db_user_var = ctk.StringVar(value="SYSDBA")
        self.db_pass_var = ctk.StringVar(value="admin2517")
        self.time_1_var = ctk.StringVar(value=self.config.get("time_1", ""))
        self.time_2_var = ctk.StringVar(value=self.config.get("time_2", ""))
        self.time_3_var = ctk.StringVar(value=self.config.get("time_3", ""))
        self.retention_days_var = ctk.StringVar(value=str(self.config.get("retention_days", 7)))
        
        self.time_1_var.trace_add("write", lambda *args: self._apply_time_mask(self.time_1_var))
        self.time_2_var.trace_add("write", lambda *args: self._apply_time_mask(self.time_2_var))
        self.time_3_var.trace_add("write", lambda *args: self._apply_time_mask(self.time_3_var))

        self.setup_ui()
        self.check_service_status()
        
        # Não iniciamos mais a thread do schedule em memória
        # O agendamento agora é feito via Tarefas do Windows

    def load_config(self):
        if os.path.exists(CONFIG_FILE):
            try:
                with open(CONFIG_FILE, 'r', encoding='utf-8') as f:
                    self.config = json.load(f)
            except Exception:
                self.config = {}
        else:
            self.config = {}

    def save_config(self):
        try:
            retention = int(self.retention_days_var.get())
        except ValueError:
            retention = 7

        self.config = {
            "db_path": self.db_path_var.get(),
            "dest_path": self.dest_path_var.get(),
            "gbak_path": self.gbak_path_var.get(),
            "time_1": self.time_1_var.get(),
            "time_2": self.time_2_var.get(),
            "time_3": self.time_3_var.get(),
            "retention_days": retention,
        }
        with open(CONFIG_FILE, 'w', encoding='utf-8') as f:
            json.dump(self.config, f, indent=4)

    def setup_ui(self):
        # Título
        title_label = ctk.CTkLabel(self, text="Automatize Backup", font=ctk.CTkFont(size=20, weight="bold"))
        title_label.pack(pady=(20, 10))

        # Tabview
        self.tabview = ctk.CTkTabview(self, width=550)
        self.tabview.pack(padx=20, pady=10, fill="both", expand=True)
        
        self.tabview.add("Agendamento")
        self.tabview.add("Restauração")
        
        # --- Aba Agendamento ---
        frame = self.tabview.tab("Agendamento")

        # 1. Banco de Dados
        ctk.CTkLabel(frame, text="Caminho do Banco (.fdb):").grid(row=0, column=0, padx=10, pady=(10, 0), sticky="w")
        db_entry = ctk.CTkEntry(frame, textvariable=self.db_path_var, width=350)
        db_entry.grid(row=1, column=0, padx=10, pady=5)
        db_btn = ctk.CTkButton(frame, text="Procurar", width=100, command=self.browse_db)
        db_btn.grid(row=1, column=1, padx=10, pady=5)

        # 2. Destino do Backup
        ctk.CTkLabel(frame, text="Pasta de Destino do Backup:").grid(row=2, column=0, padx=10, pady=(10, 0), sticky="w")
        dest_entry = ctk.CTkEntry(frame, textvariable=self.dest_path_var, width=350)
        dest_entry.grid(row=3, column=0, padx=10, pady=5)
        dest_btn = ctk.CTkButton(frame, text="Procurar", width=100, command=self.browse_dest)
        dest_btn.grid(row=3, column=1, padx=10, pady=5)

        # 3. Caminho gbak.exe
        ctk.CTkLabel(frame, text="Caminho do gbak.exe:").grid(row=4, column=0, padx=10, pady=(10, 0), sticky="w")
        gbak_entry = ctk.CTkEntry(frame, textvariable=self.gbak_path_var, width=350)
        gbak_entry.grid(row=5, column=0, padx=10, pady=5)
        gbak_btn = ctk.CTkButton(frame, text="Procurar", width=100, command=self.browse_gbak)
        gbak_btn.grid(row=5, column=1, padx=10, pady=5)

        # Credenciais removidas da interface e ocultas no sistema.

        # 4. Retenção
        ctk.CTkLabel(frame, text="Manter backups por (dias):").grid(row=6, column=0, padx=10, pady=(10, 0), sticky="w")
        retention_entry = ctk.CTkEntry(frame, textvariable=self.retention_days_var, width=100)
        retention_entry.grid(row=7, column=0, padx=10, pady=5, sticky="w")

        # Status do Serviço (Novo)
        self.service_status_frame = ctk.CTkFrame(frame, fg_color="transparent")
        self.service_status_frame.grid(row=8, column=0, columnspan=2, pady=10, sticky="w")
        
        ctk.CTkLabel(self.service_status_frame, text="Status do Agendamento: ").pack(side="left", padx=(10, 0))
        self.service_status_indicator = ctk.CTkLabel(self.service_status_frame, text="● Offline", text_color="red", font=ctk.CTkFont(weight="bold", size=14))
        self.service_status_indicator.pack(side="left", padx=5)

        self.start_service_btn = ctk.CTkButton(self.service_status_frame, text="Iniciar Serviço", width=120, fg_color="#5cb85c", hover_color="#4cae4c", command=self.save_and_apply)
        self.start_service_btn.pack(side="left", padx=(20, 10))

        self.stop_service_btn = ctk.CTkButton(self.service_status_frame, text="Parar Serviço", width=120, fg_color="#d9534f", hover_color="#c9302c", command=self.stop_service)
        self.stop_service_btn.pack(side="left", padx=10)

        # 5. Agendamento
        time_frame = ctk.CTkFrame(frame, fg_color="transparent")
        time_frame.grid(row=9, column=0, columnspan=2, pady=10, sticky="we")

        ctk.CTkLabel(time_frame, text="Horário 1 (HH:MM):").grid(row=0, column=0, padx=10, pady=5, sticky="w")
        t1_entry = ctk.CTkEntry(time_frame, textvariable=self.time_1_var, width=100, placeholder_text="Ex: 12:00")
        t1_entry.grid(row=0, column=1, padx=10, pady=5, sticky="w")
        t1_entry.bind("<FocusOut>", lambda e: self.time_1_var.set(self.auto_format_time(self.time_1_var.get())))

        ctk.CTkLabel(time_frame, text="Horário 2 (HH:MM):").grid(row=0, column=2, padx=10, pady=5, sticky="w")
        t2_entry = ctk.CTkEntry(time_frame, textvariable=self.time_2_var, width=100, placeholder_text="Ex: 18:00")
        t2_entry.grid(row=0, column=3, padx=10, pady=5, sticky="w")
        t2_entry.bind("<FocusOut>", lambda e: self.time_2_var.set(self.auto_format_time(self.time_2_var.get())))

        ctk.CTkLabel(time_frame, text="Horário 3 (HH:MM):").grid(row=1, column=0, padx=10, pady=5, sticky="w")
        t3_entry = ctk.CTkEntry(time_frame, textvariable=self.time_3_var, width=100, placeholder_text="Ex: 22:00")
        t3_entry.grid(row=1, column=1, padx=10, pady=5, sticky="w")
        t3_entry.bind("<FocusOut>", lambda e: self.time_3_var.set(self.auto_format_time(self.time_3_var.get())))

        # Botões de Ação
        btn_frame = ctk.CTkFrame(frame, fg_color="transparent")
        btn_frame.grid(row=10, column=0, columnspan=2, pady=20)

        save_btn = ctk.CTkButton(btn_frame, text="Salvar Configurações", width=250, command=self.just_save)
        save_btn.grid(row=0, column=0, padx=10, pady=10)

        run_btn = ctk.CTkButton(btn_frame, text="Testar Backup Agora", width=200, command=self.run_manual_backup)
        run_btn.grid(row=0, column=1, padx=10, pady=10)
        
        # --- Aba Restauração ---
        restore_frame = self.tabview.tab("Restauração")
        
        self.restore_src_var = ctk.StringVar()
        self.restore_dest_var = ctk.StringVar()
        
        ctk.CTkLabel(restore_frame, text="1. Arquivo de Origem (.zip ou .gbak):").grid(row=0, column=0, padx=10, pady=(20, 0), sticky="w")
        src_entry = ctk.CTkEntry(restore_frame, textvariable=self.restore_src_var, width=350)
        src_entry.grid(row=1, column=0, padx=10, pady=5)
        src_btn = ctk.CTkButton(restore_frame, text="Procurar", width=100, command=self.browse_restore_src)
        src_btn.grid(row=1, column=1, padx=10, pady=5)

        ctk.CTkLabel(restore_frame, text="2. Pasta de Destino da Restauração:").grid(row=2, column=0, padx=10, pady=(20, 0), sticky="w")
        dest_res_entry = ctk.CTkEntry(restore_frame, textvariable=self.restore_dest_var, width=350)
        dest_res_entry.grid(row=3, column=0, padx=10, pady=5)
        dest_res_btn = ctk.CTkButton(restore_frame, text="Procurar", width=100, command=self.browse_restore_dest)
        dest_res_btn.grid(row=3, column=1, padx=10, pady=5)

        restore_action_btn = ctk.CTkButton(restore_frame, text="Iniciar Restauração", width=250, fg_color="#d9534f", hover_color="#c9302c", command=self.run_manual_restore)
        restore_action_btn.grid(row=4, column=0, columnspan=2, pady=40)

        self.status_label = ctk.CTkLabel(self, text="Status: Verificando...", text_color="#333333", font=ctk.CTkFont(weight="bold"))
        self.status_label.pack(pady=5)

        # Footer: Informações do Desenvolvedor
        footer_label = ctk.CTkLabel(
            self, 
            text="Desenvolvedor: Wilquer Oliveira  |  Sugestões / Opinião: wilqueroliveira5@gmail.com",
            text_color="#1f538d",
            font=ctk.CTkFont(size=12, weight="bold")
        )
        footer_label.pack(side="bottom", pady=(20, 10))

    def browse_db(self):
        filename = filedialog.askopenfilename(title="Selecione o Banco de Dados", filetypes=[("Firebird DB", "*.fdb"), ("Todos os Arquivos", "*.*")])
        if filename:
            self.db_path_var.set(filename)

    def browse_dest(self):
        dirname = filedialog.askdirectory(title="Selecione a Pasta de Destino")
        if dirname:
            self.dest_path_var.set(dirname)

    def browse_gbak(self):
        filename = filedialog.askopenfilename(title="Selecione o gbak.exe", filetypes=[("Executable", "*.exe"), ("Todos os Arquivos", "*.*")])
        if filename:
            self.gbak_path_var.set(filename)

    def _apply_time_mask(self, var):
        val = var.get()
        # Evita loops recursivos se a variável for vazia
        if not val:
            return
            
        nums = ''.join(filter(str.isdigit, val))
        
        if len(nums) > 4:
            nums = nums[:4]
            
        if len(nums) >= 3:
            formatted = f"{nums[:2]}:{nums[2:]}"
        else:
            formatted = nums
            
        if formatted != val:
            var.set(formatted)

    def auto_format_time(self, time_str):
        if not time_str:
            return time_str
            
        t = time_str.strip()
        
        # Se for formato HH:MM:SS, pega só HH:MM
        if t.count(":") == 2:
            parts = t.split(":")
            t = f"{parts[0]}:{parts[1]}"
            
        t_nums = t.replace(":", "")
        
        if len(t_nums) <= 2 and t_nums.isdigit():
            t = f"{int(t_nums):02d}:00"
        elif len(t_nums) == 3 and t_nums.isdigit():
            t = f"0{t_nums[0]}:{t_nums[1:]}"
        elif len(t_nums) >= 4 and t_nums.isdigit():
            t = f"{t_nums[:2]}:{t_nums[2:4]}"
            
        return t

    def validate_times(self):
        t1 = self.auto_format_time(self.time_1_var.get())
        t2 = self.auto_format_time(self.time_2_var.get())
        t3 = self.auto_format_time(self.time_3_var.get())
        
        self.time_1_var.set(t1)
        self.time_2_var.set(t2)
        self.time_3_var.set(t3)

        import re
        times = [t1, t2, t3]
        
        # Regex para formato HH:MM (00:00 a 23:59)
        pattern = re.compile(r"^([01][0-9]|2[0-3]):[0-5][0-9]$")
        
        for i, t in enumerate(times):
            if t: # Se o campo não estiver vazio
                if not pattern.match(t):
                    messagebox.showerror("Erro", f"O Horário {i+1} ('{t}') é inválido.\n\nPor favor, verifique o formato.\nExemplo: 23:40")
                    return False
        return True

    def just_save(self):
        if not self.validate_times():
            return
        self.save_config()
        messagebox.showinfo("Sucesso", "Configurações salvas com sucesso!")

    def save_and_apply(self):
        if not self.validate_times():
            return
            
        self.save_config()
        self.apply_windows_schedules()
        self.check_service_status()
        messagebox.showinfo("Sucesso", "Serviço de backup iniciado com sucesso no Windows!")

    def stop_service(self):
        self.remove_windows_schedules(show_msg=True)
        self.check_service_status()

    def check_service_status(self):
        startupinfo = None
        if os.name == 'nt':
            startupinfo = subprocess.STARTUPINFO()
            startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
            
        active = False
        for task_name in ["FirebirdBackup_1", "FirebirdBackup_2", "FirebirdBackup_3"]:
            cmd = ["schtasks", "/query", "/tn", task_name]
            try:
                result = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, startupinfo=startupinfo)
                if result.returncode == 0:
                    active = True
                    break
            except Exception:
                pass
        
        if active:
            self.service_status_indicator.configure(text="● Online", text_color="green")
            self.stop_service_btn.configure(state="normal")
            if hasattr(self, 'start_service_btn'):
                self.start_service_btn.configure(state="disabled")
            self.update_status("Serviço Iniciado", "#008000")
        else:
            self.service_status_indicator.configure(text="● Offline", text_color="red")
            self.stop_service_btn.configure(state="disabled")
            if hasattr(self, 'start_service_btn'):
                self.start_service_btn.configure(state="normal")
            self.update_status("Serviço Parado", "#cc0000")

    def update_status(self, text, color="#333333"):
        self.status_label.configure(text=f"Status: {text}", text_color=color)

    def run_manual_backup(self):
        self.update_status("Realizando backup, aguarde...", "#cc7a00") # Laranja escuro ao invés de amarelo
        self.update() # Força a interface a atualizar
        
        # Rodar numa thread para não congelar a GUI
        threading.Thread(target=self._backup_task, daemon=True).start()

    def _backup_task(self):
        import base64
        db_user = base64.b64decode("U1lTREJB").decode()
        db_pass = base64.b64decode("YWRtaW4yNTE3").decode()
        
        try:
            retention = int(self.retention_days_var.get())
        except ValueError:
            retention = 7

        success, msg = perform_backup(
            self.db_path_var.get(),
            self.dest_path_var.get(),
            self.gbak_path_var.get(),
            db_user,
            db_pass,
            retention_days=retention
        )
        
        if success:
            self.update_status(f"Backup concluído: {datetime.datetime.now().strftime('%H:%M:%S')}", "#008000") # Verde escuro
            messagebox.showinfo("Sucesso", msg)
        else:
            self.update_status("Erro no backup", "#cc0000") # Vermelho escuro
            messagebox.showerror("Erro", f"Falha ao realizar o backup:\n{msg}")

    def browse_restore_src(self):
        filename = filedialog.askopenfilename(title="Selecione o Backup", filetypes=[("Zip / Gbak", "*.zip *.gbak"), ("Todos os Arquivos", "*.*")])
        if filename:
            self.restore_src_var.set(filename)

    def browse_restore_dest(self):
        dirname = filedialog.askdirectory(title="Selecione a Pasta de Destino")
        if dirname:
            self.restore_dest_var.set(dirname)

    def run_manual_restore(self):
        self.update_status("Realizando restauração, aguarde...", "#cc7a00")
        self.update()
        threading.Thread(target=self._restore_task, daemon=True).start()

    def _restore_task(self):
        import base64
        import os
        from pathlib import Path
        
        db_user = base64.b64decode("U1lTREJB").decode()
        db_pass = base64.b64decode("YWRtaW4yNTE3").decode()

        src_path = self.restore_src_var.get()
        dest_dir = self.restore_dest_var.get()
        
        final_dest_fdb = ""
        if src_path and dest_dir:
            base_name = Path(src_path).stem
            if "_backup" in base_name:
                base_name = base_name.split("_backup")[0]
            
            final_dest_fdb = os.path.join(dest_dir, f"{base_name}_restaurado.fdb")

        success, msg = perform_restore(
            src_path,
            final_dest_fdb,
            self.gbak_path_var.get(),
            db_user,
            db_pass
        )
        
        if success:
            self.update_status(f"Restauração concluída: {datetime.datetime.now().strftime('%H:%M:%S')}", "#008000")
            messagebox.showinfo("Sucesso", msg)
        else:
            self.update_status("Erro na restauração", "#cc0000")
            messagebox.showerror("Erro", f"Falha ao restaurar:\n{msg}")

    # --- Lógica do Agendador do Windows ---
    def apply_windows_schedules(self):
        # Primeiro, limpar as antigas
        self.remove_windows_schedules(show_msg=False)

        t1 = self.time_1_var.get()
        t2 = self.time_2_var.get()
        t3 = self.time_3_var.get()

        is_frozen = getattr(sys, 'frozen', False)
        
        if is_frozen:
            # Se for um executável compilado (.exe)
            run_command = f'"{sys.executable}" --background'
        else:
            # Se estiver rodando como script Python (.py)
            script_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "background_job.py")
            
            # Obter o caminho do pythonw.exe (roda invisível)
            python_exe = sys.executable
            pythonw_exe = python_exe.replace("python.exe", "pythonw.exe")
            if not os.path.exists(pythonw_exe):
                pythonw_exe = python_exe # Fallback se pythonw não existir

            # O comando que o Windows vai rodar
            run_command = f'"{pythonw_exe}" "{script_path}"'

        count = 0
        for i, t in enumerate([t1, t2, t3]):
            if t and len(t) == 5 and ":" in t:
                task_name = f"FirebirdBackup_{i+1}"
                
                # schtasks /create /tn "TaskName" /tr "comando" /sc daily /st HH:MM /f
                cmd = [
                    "schtasks", "/create",
                    "/tn", task_name,
                    "/tr", run_command,
                    "/sc", "daily",
                    "/st", t,
                    "/f"
                ]
                
                # Executa ocultando a janela
                startupinfo = None
                if os.name == 'nt':
                    startupinfo = subprocess.STARTUPINFO()
                    startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
                    
                result = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, startupinfo=startupinfo)
                if result.returncode == 0:
                    count += 1
                else:
                    print(f"Erro ao agendar {task_name}: {result.stderr}")
                    
        print(f"{count} tarefas agendadas no Windows.")

    def remove_windows_schedules(self, show_msg=True):
        startupinfo = None
        if os.name == 'nt':
            startupinfo = subprocess.STARTUPINFO()
            startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
            
        for task_name in ["FirebirdBackup_1", "FirebirdBackup_2", "FirebirdBackup_3"]:
            cmd = ["schtasks", "/delete", "/tn", task_name, "/f"]
            subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, startupinfo=startupinfo)
            
        if show_msg:
            messagebox.showinfo("Serviço Parado", "Serviço de backup parado.")

    def destroy(self):
        super().destroy()

if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--background":
        import background_job
        background_job.main()
    else:
        app = BackupApp()
        app.mainloop()
