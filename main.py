import customtkinter as ctk
from tkinter import filedialog, messagebox
import configparser
import os
import sys
import subprocess
import threading
import datetime
from backup_manager import perform_backup, find_gbak, perform_restore

# Configurações do tema
ctk.set_appearance_mode("Light")  # Modes: "System" (standard), "Dark", "Light"
ctk.set_default_color_theme("blue")  # Themes: "blue" (standard), "green", "dark-blue"

CONFIG_FILE = "config.ini"

class BackupApp(ctk.CTk):
    def __init__(self):
        super().__init__()

        self.title("Automatize Backup")
        self.geometry("560x740")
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
        self.retention_days_var = ctk.StringVar(value=str(self.config.get("retention_days", 7)))
        
        # Variáveis de Dias da Semana
        self.day_names = ["Domingo", "Segunda", "Terça", "Quarta", "Quinta", "Sexta", "Sábado"]
        self.day_vars = {}
        selected_days_str = self.config.get("selected_days", "")
        selected_days = [d.strip() for d in selected_days_str.split(",")] if selected_days_str else []
        for day in self.day_names:
            is_selected = day in selected_days
            self.day_vars[day] = ctk.BooleanVar(value=is_selected)

        # Variáveis de horário (00:00 a 23:00)
        self.time_vars = {}
        selected_times_str = self.config.get("selected_times", "")
        selected_times = [t.strip() for t in selected_times_str.split(",")] if selected_times_str else []
        for i in range(24):
            time_str = f"{i:02d}:00"
            is_selected = time_str in selected_times
            self.time_vars[time_str] = ctk.BooleanVar(value=is_selected)

        self.setup_ui()
        self.check_service_status()
        
        # Não iniciamos mais a thread do schedule em memória
        # O agendamento agora é feito via Tarefas do Windows

    def load_config(self):
        self.config = {}
        if os.path.exists(CONFIG_FILE):
            try:
                parser = configparser.ConfigParser()
                parser.read(CONFIG_FILE, encoding='utf-8')
                if 'Settings' in parser:
                    self.config = dict(parser['Settings'])
                    if 'retention_days' in self.config:
                        self.config['retention_days'] = int(self.config['retention_days'])
            except Exception:
                self.config = {}

    def save_config(self):
        try:
            retention = int(self.retention_days_var.get())
        except ValueError:
            retention = 7

        parser = configparser.ConfigParser()
        parser['Settings'] = {
            "db_path": self.db_path_var.get(),
            "dest_path": self.dest_path_var.get(),
            "gbak_path": self.gbak_path_var.get(),
            "selected_days": ",".join([d for d, var in self.day_vars.items() if var.get()]),
            "selected_times": ",".join([t for t, var in self.time_vars.items() if var.get()]),
            "retention_days": str(retention),
        }
        with open(CONFIG_FILE, 'w', encoding='utf-8') as f:
            parser.write(f)
        self.config = dict(parser['Settings'])
        self.config['retention_days'] = retention

    def setup_ui(self):
        # Título
        title_label = ctk.CTkLabel(self, text="Automatize Backup", font=ctk.CTkFont(size=22, weight="bold"))
        title_label.pack(pady=(15, 5))

        # Tabview
        self.tabview = ctk.CTkTabview(self, width=540)
        self.tabview.pack(padx=10, pady=5, fill="both", expand=True)
        
        self.tabview.add("Agendamento")
        self.tabview.add("Restauração")
        
        # --- Aba Agendamento ---
        frame = self.tabview.tab("Agendamento")

        # Grupo de Caminhos
        paths_frame = ctk.CTkFrame(frame, fg_color="transparent")
        paths_frame.pack(fill="x", padx=10, pady=(5, 0))
        
        ctk.CTkLabel(paths_frame, text="Caminho do Banco (.fdb):", font=ctk.CTkFont(weight="bold")).grid(row=0, column=0, padx=5, pady=3, sticky="w")
        ctk.CTkEntry(paths_frame, textvariable=self.db_path_var, width=210, height=28).grid(row=0, column=1, padx=5, pady=3)
        ctk.CTkButton(paths_frame, text="Procurar", width=70, height=28, command=self.browse_db).grid(row=0, column=2, padx=5, pady=3)

        ctk.CTkLabel(paths_frame, text="Destino do Backup:", font=ctk.CTkFont(weight="bold")).grid(row=1, column=0, padx=5, pady=3, sticky="w")
        ctk.CTkEntry(paths_frame, textvariable=self.dest_path_var, width=210, height=28).grid(row=1, column=1, padx=5, pady=3)
        ctk.CTkButton(paths_frame, text="Procurar", width=70, height=28, command=self.browse_dest).grid(row=1, column=2, padx=5, pady=3)

        ctk.CTkLabel(paths_frame, text="Caminho gbak.exe:", font=ctk.CTkFont(weight="bold")).grid(row=2, column=0, padx=5, pady=3, sticky="w")
        ctk.CTkEntry(paths_frame, textvariable=self.gbak_path_var, width=210, height=28).grid(row=2, column=1, padx=5, pady=3)
        ctk.CTkButton(paths_frame, text="Procurar", width=70, height=28, command=self.browse_gbak).grid(row=2, column=2, padx=5, pady=3)

        # Divisor
        ctk.CTkFrame(frame, height=2, fg_color="#d3d3d3").pack(fill="x", padx=15, pady=10)

        # 5. Agendamento (Dias e Horários)
        schedule_frame = ctk.CTkFrame(frame, fg_color="transparent")
        schedule_frame.pack(fill="both", expand=True, padx=10)

        # Esquerda: Dias da Semana
        left_frame = ctk.CTkFrame(schedule_frame, fg_color="#f0f4f8", corner_radius=8)
        left_frame.pack(side="left", fill="y", padx=(0, 10))
        
        ctk.CTkLabel(left_frame, text="DIAS DA SEMANA", font=ctk.CTkFont(weight="bold", size=12), text_color="#666666").pack(pady=(10, 5), padx=10, anchor="w")

        self.day_checkboxes = []
        for day in self.day_names:
            cb = ctk.CTkCheckBox(left_frame, text=day, variable=self.day_vars[day], checkbox_width=16, checkbox_height=16)
            cb.pack(anchor="w", pady=3, padx=15)
            self.day_checkboxes.append(cb)

        # Direita: Horários
        right_frame = ctk.CTkFrame(schedule_frame, fg_color="#f0f4f8", corner_radius=8)
        right_frame.pack(side="left", fill="both", expand=True)

        ctk.CTkLabel(right_frame, text="HORÁRIOS", font=ctk.CTkFont(weight="bold", size=12), text_color="#666666").pack(pady=(10, 5), padx=10, anchor="w")

        time_grid = ctk.CTkFrame(right_frame, fg_color="transparent")
        time_grid.pack(fill="both", expand=True, padx=5, pady=(0, 10))

        self.time_checkboxes = []
        for i in range(24):
            time_str = f"{i:02d}:00"
            col = i // 6
            row = i % 6
            cb = ctk.CTkCheckBox(time_grid, text=time_str, variable=self.time_vars[time_str], width=60, checkbox_width=16, checkbox_height=16)
            cb.grid(row=row, column=col, padx=8, pady=3, sticky="w")
            self.time_checkboxes.append(cb)

        # Divisor
        ctk.CTkFrame(frame, height=2, fg_color="#d3d3d3").pack(fill="x", padx=15, pady=10)

        # Grupo Configurações & Status
        config_frame = ctk.CTkFrame(frame, fg_color="transparent")
        config_frame.pack(fill="x", padx=10)

        # Esquerda: Retenção
        ret_frame = ctk.CTkFrame(config_frame, fg_color="transparent")
        ret_frame.pack(side="left")
        ctk.CTkLabel(ret_frame, text="Manter backups (dias):", font=ctk.CTkFont(weight="bold")).pack(side="left", padx=5)
        ctk.CTkEntry(ret_frame, textvariable=self.retention_days_var, width=50, height=28).pack(side="left", padx=5)

        # Direita: Status
        self.service_status_frame = ctk.CTkFrame(config_frame, fg_color="transparent")
        self.service_status_frame.pack(side="right")
        
        self.service_status_indicator = ctk.CTkLabel(self.service_status_frame, text="● Offline", text_color="red", font=ctk.CTkFont(weight="bold", size=13))
        self.service_status_indicator.pack(side="left", padx=(0, 10))

        self.start_service_btn = ctk.CTkButton(self.service_status_frame, text="Iniciar", width=100, height=28, fg_color="#5cb85c", hover_color="#4cae4c", command=self.save_and_apply)
        self.start_service_btn.pack(side="left", padx=5)

        self.stop_service_btn = ctk.CTkButton(self.service_status_frame, text="Parar Serviço", width=100, height=28, fg_color="#d9534f", hover_color="#c9302c", command=self.stop_service)
        self.stop_service_btn.pack(side="left", padx=5)

        # Botões de Ação
        btn_frame = ctk.CTkFrame(frame, fg_color="transparent")
        btn_frame.pack(pady=(15, 5))

        self.run_btn = ctk.CTkButton(btn_frame, text="Fazer Backup Agora", width=250, height=35, command=self.run_manual_backup)
        self.run_btn.pack(pady=10)
        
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

    def validate_selections(self):
        has_day = any(var.get() for var in self.day_vars.values())
        has_time = any(var.get() for var in self.time_vars.values())
        
        if not has_day:
            messagebox.showwarning("Aviso", "Por favor, selecione pelo menos um dia da semana para o backup.")
            return False
        if not has_time:
            messagebox.showwarning("Aviso", "Por favor, selecione pelo menos um horário para o backup.")
            return False
        return True

    def just_save(self):
        if not self.validate_selections():
            return
        self.save_config()
        messagebox.showinfo("Sucesso", "Configurações salvas com sucesso!")

    def save_and_apply(self):
        if not self.validate_selections():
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
        task_names = [f"FirebirdBackup_{i:02d}00" for i in range(24)] + ["FirebirdBackup_1", "FirebirdBackup_2", "FirebirdBackup_3"]
        for task_name in task_names:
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
            self._toggle_ui_state("disabled")
        else:
            self.service_status_indicator.configure(text="● Offline", text_color="red")
            self.stop_service_btn.configure(state="disabled")
            if hasattr(self, 'start_service_btn'):
                self.start_service_btn.configure(state="normal")
            self.update_status("Serviço Parado", "#cc0000")
            self._toggle_ui_state("normal")

    def _toggle_ui_state(self, state):
        if hasattr(self, 'day_checkboxes'):
            for cb in self.day_checkboxes:
                cb.configure(state=state)
        if hasattr(self, 'time_checkboxes'):
            for cb in self.time_checkboxes:
                cb.configure(state=state)
        if hasattr(self, 'run_btn'):
            self.run_btn.configure(state=state)

    def update_status(self, text, color="#333333"):
        self.status_label.configure(text=f"Status: {text}", text_color=color)

    def run_manual_backup(self):
        self.update_status("Realizando backup, aguarde...", "#cc7a00") # Laranja escuro ao invés de amarelo
        self.update() # Força a interface a atualizar
        
        # Rodar numa thread para não congelar a GUI
        threading.Thread(target=self._backup_task, daemon=True).start()

    def _backup_task(self):
        from dotenv import load_dotenv
        import os
        load_dotenv()
        db_user = os.getenv("DB_USER", "SYSDBA")
        db_pass = os.getenv("DB_PASS", "masterkey")
        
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

        selected_times = [t for t, var in self.time_vars.items() if var.get()]
        
        # Mapeamento para os dias em inglês aceitos pelo schtasks
        day_map = {
            "Domingo": "SUN",
            "Segunda": "MON",
            "Terça": "TUE",
            "Quarta": "WED",
            "Quinta": "THU",
            "Sexta": "FRI",
            "Sábado": "SAT"
        }
        selected_days = [day_map[d] for d, var in self.day_vars.items() if var.get()]
        days_str = ",".join(selected_days)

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
        for t in selected_times:
            if t and len(t) == 5 and ":" in t:
                task_name = f"FirebirdBackup_{t.replace(':', '')}"
                
                cmd = [
                    "schtasks", "/create",
                    "/tn", task_name,
                    "/tr", run_command,
                    "/sc", "weekly",
                    "/d", days_str,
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
            
        task_names = [f"FirebirdBackup_{i:02d}00" for i in range(24)] + ["FirebirdBackup_1", "FirebirdBackup_2", "FirebirdBackup_3"]
        for task_name in task_names:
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
