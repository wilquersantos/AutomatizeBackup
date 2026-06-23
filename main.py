import customtkinter as ctk
from tkinter import filedialog, messagebox
import configparser
import os
import sys
import subprocess
import threading
import datetime
from backup_manager import perform_backup, find_gbak, perform_restore
from pathlib import Path
from logger import log_event as log
try:
    import security
except ImportError:
    pass

# Configurações do tema
ctk.set_appearance_mode("Light")  # Modes: "System" (standard), "Dark", "Light"
ctk.set_default_color_theme("blue")  # Themes: "blue" (standard), "green", "dark-blue"

def get_app_dir():
    if getattr(sys, 'frozen', False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.abspath(__file__))

CONFIG_FILE = os.path.join(get_app_dir(), "AutoBkp", "config.ini")

class BackupApp(ctk.CTk):
    def __init__(self):
        super().__init__()

        try:
            import version
            app_version = f" v{version.__version__}"
        except ImportError:
            app_version = ""
            
        self.title(f"Automatize Backup{app_version}")
        
        # Dimensões da janela
        window_width = 580
        window_height = 600
        
        # Obter a dimensão da tela
        screen_width = self.winfo_screenwidth()
        screen_height = self.winfo_screenheight()
        
        # Calcular posição x e y para o centro da tela
        center_x = int(screen_width / 2 - window_width / 2)
        center_y = int(screen_height / 2 - window_height / 2)
        
        # Definir a geometria com tamanho e posição centralizada
        self.geometry(f"{window_width}x{window_height}+{center_x}+{center_y}")
        self.resizable(False, False)

        # Configurar o ícone
        base_path = getattr(sys, '_MEIPASS', os.path.dirname(os.path.abspath(__file__)))
        icon_path = os.path.join(base_path, "backup-do-servidor.ico")
        if os.path.exists(icon_path):
            try:
                self.iconbitmap(icon_path)
            except Exception as e:
                print(f"Erro ao carregar ícone: {e}")

        self.load_config()

        app_dir = get_app_dir()
        
        # Se o aplicativo foi instalado dentro de uma subpasta "AutoBkp",
        # a pasta raiz do sistema (onde ficam BD e firebird) é a pasta "pai" dele.
        if os.path.basename(app_dir).lower() == "autobkp":
            system_dir = os.path.dirname(app_dir)
        else:
            system_dir = app_dir
        
        # Caminhos dinâmicos baseados na pasta raiz do sistema
        dynamic_db_path = os.path.join(system_dir, "BD", "SYNDPONTO.FDB")
        dynamic_gbak_path = os.path.join(system_dir, "firebird", "Firebird-3.0.10_64", "gbak.exe")
        
        config_db = self.config.get("db_path", "")
        if not config_db:
            # Se não tem configuração ainda, força o uso do caminho dinâmico da instalação
            config_db = dynamic_db_path

        config_gbak = self.config.get("gbak_path", "")
        if not config_gbak:
            # Se não tem configuração, usa o dinâmico
            config_gbak = dynamic_gbak_path

        # --- Variáveis ---
        self.db_path_var = ctk.StringVar(value=config_db)
        self.dest_path_var = ctk.StringVar(value=self.config.get("dest_path", ""))
        self.gbak_path_var = ctk.StringVar(value=config_gbak)
        
        self.remote_host_var = ctk.StringVar(value=self.config.get("remote_host", "smtp.gmail.com"))
        self.remote_user_var = ctk.StringVar(value=self.config.get("remote_user", ""))
        from remote_sender import unobscure_password
        self.remote_pass_var = ctk.StringVar(value=unobscure_password(self.config.get("remote_pass", "")))
        self.remote_split_var = ctk.StringVar(value=self.config.get("remote_split", "Único (Não dividir)"))
        try:
            db_user_val, db_pass_val = security.get_db_credentials()
        except Exception:
            db_user_val = "SYSDBA"
            db_pass_val = "admin2517"

        self.db_user_var = ctk.StringVar(value=db_user_val)
        self.db_pass_var = ctk.StringVar(value=db_pass_val)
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

    def save_config(self, retention=None):
        if retention is None:
            retention = str(self.retention_days_var.get())
        parser = configparser.ConfigParser()
        from remote_sender import obscure_password
        parser['Settings'] = {
            "db_path": self.db_path_var.get(),
            "dest_path": self.dest_path_var.get(),
            "gbak_path": self.gbak_path_var.get(),
            "selected_days": ",".join([d for d, var in self.day_vars.items() if var.get()]),
            "selected_times": ",".join([t for t, var in self.time_vars.items() if var.get()]),
            "retention_days": str(retention),
            "remote_enable": "True",
            "remote_protocol": "SMTP (E-mail)",
            "remote_host": self.remote_host_var.get(),
            "remote_user": self.remote_user_var.get(),
            "remote_pass": obscure_password(self.remote_pass_var.get()),
            "remote_split": self.remote_split_var.get(),
        }
        
        config_dir = os.path.dirname(CONFIG_FILE)
        os.makedirs(config_dir, exist_ok=True)
        
        with open(CONFIG_FILE, 'w', encoding='utf-8') as f:
            parser.write(f)
        self.config = dict(parser['Settings'])
        self.config['retention_days'] = retention

    def setup_ui(self):
        # Título
        title_label = ctk.CTkLabel(self, text="Automatize Backup", font=ctk.CTkFont(size=22, weight="bold"))
        title_label.pack(pady=(5, 5))

        # Tabview
        self.tabview = ctk.CTkTabview(self, width=540)
        self.tabview.pack(padx=10, pady=5, fill="both", expand=True)
        
        self.tabview.add("Agendamento")
        self.tabview.add("Restauração")
        self.tabview.add("Envio Remoto")
        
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
        ctk.CTkFrame(frame, height=2, fg_color="#d3d3d3").pack(fill="x", padx=15, pady=5)

        # 5. Agendamento (Dias e Horários)
        schedule_frame = ctk.CTkFrame(frame, fg_color="transparent")
        schedule_frame.pack(fill="both", expand=True, padx=10)

        # Esquerda: Dias da Semana
        left_frame = ctk.CTkFrame(schedule_frame, fg_color="#f0f4f8", corner_radius=8)
        left_frame.pack(side="left", fill="y", padx=(0, 10))
        
        ctk.CTkLabel(left_frame, text="DIAS DA SEMANA", font=ctk.CTkFont(weight="bold", size=12), text_color="#666666").pack(pady=(5, 2), padx=10, anchor="w")

        self.day_checkboxes = []
        for day in self.day_names:
            cb = ctk.CTkCheckBox(left_frame, text=day, variable=self.day_vars[day], checkbox_width=16, checkbox_height=16)
            cb.pack(anchor="w", pady=1, padx=15)
            self.day_checkboxes.append(cb)

        # Direita: Horários
        right_frame = ctk.CTkFrame(schedule_frame, fg_color="#f0f4f8", corner_radius=8)
        right_frame.pack(side="left", fill="both", expand=True)

        ctk.CTkLabel(right_frame, text="HORÁRIOS", font=ctk.CTkFont(weight="bold", size=12), text_color="#666666").pack(pady=(5, 2), padx=10, anchor="w")

        time_grid = ctk.CTkFrame(right_frame, fg_color="transparent")
        time_grid.pack(fill="both", expand=True, padx=5, pady=(0, 5))

        self.time_checkboxes = []
        for i in range(24):
            time_str = f"{i:02d}:00"
            col = i // 6
            row = i % 6
            cb = ctk.CTkCheckBox(time_grid, text=time_str, variable=self.time_vars[time_str], width=60, checkbox_width=16, checkbox_height=16)
            cb.grid(row=row, column=col, padx=8, pady=1, sticky="w")
            self.time_checkboxes.append(cb)

        # Divisor
        ctk.CTkFrame(frame, height=2, fg_color="#d3d3d3").pack(fill="x", padx=15, pady=5)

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
        btn_frame.pack(pady=(5, 5))

        self.run_btn = ctk.CTkButton(btn_frame, text="Fazer Backup Agora", width=250, height=35, command=self.run_manual_backup)
        self.run_btn.pack(pady=5)
        
        # --- Aba Restauração ---
        restore_frame = self.tabview.tab("Restauração")
        
        self.restore_src_var = ctk.StringVar()
        self.restore_dest_var = ctk.StringVar()
        
        ctk.CTkLabel(restore_frame, text="1. Arquivo de Origem (.zip ou .gbak):").grid(row=0, column=0, padx=10, pady=(20, 0), sticky="w")
        src_entry = ctk.CTkEntry(restore_frame, textvariable=self.restore_src_var, width=350)
        src_entry.grid(row=1, column=0, padx=10, pady=5)
        src_btn = ctk.CTkButton(restore_frame, text="Procurar", width=100, command=self.browse_restore_src)
        src_btn.grid(row=1, column=1, padx=10, pady=5)

        ctk.CTkLabel(restore_frame, text="Destino: O banco será restaurado automaticamente na pasta do sistema principal.", text_color="gray").grid(row=2, column=0, columnspan=2, padx=10, pady=(20, 0), sticky="w")

        restore_action_btn = ctk.CTkButton(restore_frame, text="Iniciar Restauração", width=250, fg_color="#d9534f", hover_color="#c9302c", command=self.run_manual_restore)
        restore_action_btn.grid(row=4, column=0, columnspan=2, pady=40)

        # --- Aba Envio Remoto ---
        remote_frame = self.tabview.tab("Envio Remoto")
        
        ctk.CTkLabel(remote_frame, text="Servidor SMTP (Gmail, etc):").grid(row=0, column=0, padx=10, pady=5, sticky="w")
        ctk.CTkEntry(remote_frame, textvariable=self.remote_host_var, width=250).grid(row=0, column=1, padx=10, pady=5, sticky="w")
        
        ctk.CTkLabel(remote_frame, text="E-mail Remetente/Destino:").grid(row=1, column=0, padx=10, pady=5, sticky="w")
        ctk.CTkEntry(remote_frame, textvariable=self.remote_user_var, width=250).grid(row=1, column=1, padx=10, pady=5, sticky="w")
        
        ctk.CTkLabel(remote_frame, text="Senha do App (E-mail):").grid(row=2, column=0, padx=10, pady=5, sticky="w")
        ctk.CTkEntry(remote_frame, textvariable=self.remote_pass_var, width=250, show="*").grid(row=2, column=1, padx=10, pady=5, sticky="w")
        
        ctk.CTkLabel(remote_frame, text="Dividir Arquivo:").grid(row=3, column=0, padx=10, pady=5, sticky="w")
        ctk.CTkOptionMenu(remote_frame, variable=self.remote_split_var, values=["Único (Não dividir)", "Partes de 5 MB", "Partes de 10 MB", "Partes de 20 MB"]).grid(row=3, column=1, padx=10, pady=5, sticky="w")
        
        btn_remote_frame = ctk.CTkFrame(remote_frame, fg_color="transparent")
        btn_remote_frame.grid(row=4, column=0, columnspan=2, pady=20)
        
        ctk.CTkButton(btn_remote_frame, text="Salvar Aba Remota", command=self.save_remote_only, fg_color="#5cb85c", hover_color="#4cae4c", width=140).pack(side="left", padx=5)
        ctk.CTkButton(btn_remote_frame, text="Enviar Teste", command=self.test_remote_connection, fg_color="#f0ad4e", hover_color="#eea236", width=140).pack(side="left", padx=5)

        self.status_label = ctk.CTkLabel(self, text="Status: Verificando...", text_color="#333333", font=ctk.CTkFont(weight="bold"))
        self.status_label.pack(pady=(5, 0))

        # Footer: Informações do Desenvolvedor
        footer_label = ctk.CTkLabel(
            self, 
            text="Desenvolvido por Wilquer Santos  |  E-mail de contato: syndatawilquer@gmail.com",
            text_color="#1f538d",
            font=ctk.CTkFont(size=12, weight="bold")
        )
        footer_label.pack(pady=(0, 5))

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

    def validate_paths(self):
        if not self.db_path_var.get().strip():
            messagebox.showwarning("Aviso", "Por favor, preencha o Caminho do Banco de Dados (.fdb).")
            return False
        if not self.dest_path_var.get().strip():
            messagebox.showwarning("Aviso", "Por favor, preencha o Destino do Backup.")
            return False
        if not self.gbak_path_var.get().strip():
            messagebox.showwarning("Aviso", "Por favor, preencha o Caminho do gbak.exe.")
            return False
        if not str(self.retention_days_var.get()).strip():
            messagebox.showwarning("Aviso", "Por favor, informe a quantidade de dias para reter os backups.")
            return False
        return True

    def validate_selections(self):
        if not self.validate_paths():
            return False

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
        log("Configurações salvas (sem iniciar serviço).", "INFO")
        messagebox.showinfo("Sucesso", "Configurações salvas com sucesso!")

    def save_and_apply(self):
        if not self.validate_selections():
            return
            
        self.save_config()
        self.apply_windows_schedules()
        self.check_service_status()
        log("Configurações salvas e serviço de backup iniciado.", "INFO")
        messagebox.showinfo("Sucesso", "Serviço de backup iniciado com sucesso no Windows!")

    def stop_service(self):
        self.remove_windows_schedules(show_msg=True)
        self.check_service_status()
        log("Serviço de backup agendado foi parado pelo usuário.", "INFO")

    def save_remote_only(self):
        self.save_config()
        log("Configurações da aba Envio Remoto salvas (isoladamente).", "INFO")
        messagebox.showinfo("Sucesso", "Configurações de envio remoto salvas!")

    def test_remote_connection(self):
        self.save_remote_only()
        from remote_sender import test_connection
        
        self.update_status("Testando conexão remota...", "#cc7a00")
        self.update()
        
        def run_test():
            success, msg = test_connection(
                "SMTP (E-mail)",
                self.remote_host_var.get(),
                self.remote_user_var.get(),
                self.remote_pass_var.get()
            )
            if success:
                self.update_status("Teste Remoto Concluído", "#008000")
                messagebox.showinfo("Teste de Conexão", msg)
            else:
                self.update_status("Erro no Teste Remoto", "#cc0000")
                messagebox.showerror("Erro de Conexão", msg)
                
        import threading
        threading.Thread(target=run_test, daemon=True).start()

    def get_task_prefix(self):
        import re
        import os
        
        # Baseia o nome do serviço na pasta ONDE O EXECUTÁVEL está, e não na pasta do banco.
        # Isso garante que se você tiver executáveis em pastas diferentes, eles serão sessões 100% isoladas.
        app_dir = get_app_dir()
        folder_name = os.path.basename(app_dir)
        
        prefix = re.sub(r'[^a-zA-Z0-9_]', '', folder_name)
        return prefix if prefix else "FirebirdBackup"

    def check_service_status(self):
        startupinfo = None
        if os.name == 'nt':
            startupinfo = subprocess.STARTUPINFO()
            startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
            
        active = False
        prefix = self.get_task_prefix()
        task_names = [f"{prefix}_{i:02d}00" for i in range(24)] + [f"{prefix}_1", f"{prefix}_2", f"{prefix}_3"]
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
        if not self.validate_paths():
            return
            
        self.update_status("Realizando backup, aguarde...", "#cc7a00") # Laranja escuro ao invés de amarelo
        self.update() # Força a interface a atualizar
        
        # Rodar numa thread para não congelar a GUI
        threading.Thread(target=self._backup_task, daemon=True).start()

    def _backup_task(self):
        try:
            db_user, db_pass = security.get_db_credentials()
        except Exception:
            db_user = "SYSDBA"
            db_pass = "admin2517"
        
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
            log(f"Backup manual concluído: {msg}", "SUCESSO")
            messagebox.showinfo("Sucesso", msg)
        else:
            self.update_status("Erro no backup", "#cc0000") # Vermelho escuro
            log(f"Falha no backup manual: {msg}", "ERRO")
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
        if not self.restore_src_var.get().strip():
            messagebox.showwarning("Aviso", "Por favor, selecione o arquivo de origem para restauração.")
            return

        class PasswordDialog(ctk.CTkToplevel):
            def __init__(self, master, title="Segurança", text="Digite a senha para restaurar:"):
                super().__init__(master)
                self.title(title)
                self.geometry("350x180")
                self.resizable(False, False)
                self.attributes("-topmost", True)
                
                # Centralizar
                self.update_idletasks()
                x = master.winfo_x() + (master.winfo_width() // 2) - 175
                y = master.winfo_y() + (master.winfo_height() // 2) - 90
                self.geometry(f"+{x}+{y}")
                
                self.password = None
                
                self.label = ctk.CTkLabel(self, text=text, font=ctk.CTkFont(weight="bold", size=14))
                self.label.pack(pady=(20, 10))
                
                self.entry = ctk.CTkEntry(self, show="*", width=250, height=35)
                self.entry.pack(pady=5)
                self.entry.bind("<Return>", self.on_ok)
                
                self.btn = ctk.CTkButton(self, text="Confirmar", command=self.on_ok, width=150, height=35, fg_color="#d9534f", hover_color="#c9302c")
                self.btn.pack(pady=(15, 10))
                
                self.entry.focus_set()
                self.transient(master)
                self.grab_set()
                self.wait_window(self)
                
            def on_ok(self, event=None):
                self.password = self.entry.get()
                self.destroy()
                
            def get_input(self):
                return self.password

        dialog = PasswordDialog(self)
        password = dialog.get_input()
        if password != "102034":
            if password is not None:
                messagebox.showerror("Erro", "Senha incorreta!")
            return

        self.update_status("Realizando restauração, aguarde...", "#cc7a00")
        self.update()
        log(f"Restauração manual iniciada. Origem: {self.restore_src_var.get()}", "INFO")
        threading.Thread(target=self._restore_task, daemon=True).start()

    def _restore_task(self):
        try:
            db_user, db_pass = security.get_db_credentials()
        except Exception:
            db_user = "SYSDBA"
            db_pass = "admin2517"

        src_path = self.restore_src_var.get()
        
        db_path = self.db_path_var.get()
        dest_dir = os.path.dirname(db_path) if db_path else "C:\\SyndPonto\\BD"
        
        final_dest_fdb = ""
        if src_path and dest_dir:
            final_dest_fdb = os.path.join(dest_dir, "SYNDPONTO.FDB")

        success, msg = perform_restore(
            src_path,
            final_dest_fdb,
            self.gbak_path_var.get(),
            db_user,
            db_pass
        )
        
        if success:
            self.update_status(f"Restauração concluída: {datetime.datetime.now().strftime('%H:%M:%S')}", "#008000")
            log(f"Restauração concluída: {msg}", "SUCESSO")
            messagebox.showinfo("Sucesso", msg)
        else:
            self.update_status("Erro na restauração", "#cc0000")
            log(f"Falha na restauração: {msg}", "ERRO")
            messagebox.showerror("Erro", f"Falha ao realizar a restauração:\n{msg}")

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

        prefix = self.get_task_prefix()
        count = 0
        for t in selected_times:
            if t and len(t) == 5 and ":" in t:
                task_name = f"{prefix}_{t.replace(':', '')}"
                
                cmd = [
                    "schtasks", "/create",
                    "/tn", task_name,
                    "/tr", run_command,
                    "/sc", "weekly",
                    "/d", days_str,
                    "/st", t,
                    "/ru", "SYSTEM",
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
                    error_msg = result.stderr.lower()
                    if "acesso negado" in error_msg or "access is denied" in error_msg:
                        messagebox.showerror("Acesso Negado", "Para agendar o backup para todos os usuários do Windows (SYSTEM), você precisa abrir este programa como Administrador.\n\nClique com o botão direito no executável e escolha 'Executar como administrador'.")
                        # Remover as tarefas que possam ter sido criadas antes de falhar
                        self.remove_windows_schedules(show_msg=False)
                        return
                    print(f"Erro ao agendar {task_name}: {result.stderr}")
                    
        print(f"{count} tarefas agendadas no Windows.")

    def remove_windows_schedules(self, show_msg=True):
        startupinfo = None
        if os.name == 'nt':
            startupinfo = subprocess.STARTUPINFO()
            startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
            
        prefix = self.get_task_prefix()
        task_names = [f"{prefix}_{i:02d}00" for i in range(24)] + [f"{prefix}_1", f"{prefix}_2", f"{prefix}_3"]
        for task_name in task_names:
            cmd = ["schtasks", "/delete", "/tn", task_name, "/f"]
            subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, startupinfo=startupinfo)
            
        if show_msg:
            messagebox.showinfo("Serviço Parado", f"Serviço de backup ({prefix}) parado.")

    def destroy(self):
        super().destroy()

if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--background":
        import background_job
        background_job.main()
    else:
        import ctypes
        import tkinter as tk
        from tkinter import messagebox

        def is_admin():
            try:
                return ctypes.windll.shell32.IsUserAnAdmin()
            except:
                return False

        if not is_admin():
            root = tk.Tk()
            root.withdraw()
            messagebox.showerror(
                "Acesso Negado",
                "O acesso de Administrador é necessário.\n\n"
                "Por favor, clique com o botão direito no executável e selecione 'Executar como administrador'."
            )
            root.destroy()
            sys.exit(1)

        app = BackupApp()
        app.mainloop()
