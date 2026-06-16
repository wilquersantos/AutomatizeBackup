import configparser
import os
import sys
import datetime
from backup_manager import perform_backup
try:
    # pyrefly: ignore [missing-import]
    import security
except ImportError:
    pass

def get_app_dir():
    if getattr(sys, 'frozen', False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.abspath(__file__))

CONFIG_FILE = os.path.join(get_app_dir(), "AutoBkp", "config.ini")

from logger import log_event

def log(msg, level="INFO"):
    log_event(msg, level)

def main():
    if not os.path.exists(CONFIG_FILE):
        log("Erro: Arquivo config.ini não encontrado. Configure pelo aplicativo primeiro.")
        return

    try:
        parser = configparser.ConfigParser()
        parser.read(CONFIG_FILE, encoding='utf-8')
        config = dict(parser['Settings']) if 'Settings' in parser else {}
    except Exception as e:
        log(f"Erro ao ler config.ini: {str(e)}")
        return

    db_path = config.get("db_path", "")
    dest_path = config.get("dest_path", "")
    gbak_path = config.get("gbak_path", "")
    retention_days = int(config.get("retention_days", 7))
    
    try:
        db_user, db_pass = security.get_db_credentials()
    except Exception:
        db_user = "SYSDBA"
        db_pass = "admin2517"

    if not all([db_path, dest_path, gbak_path]):
        log("Erro: Configurações incompletas no config.json.")
        return

    log(f"Iniciando backup em segundo plano do banco: {db_path}")
    
    success, msg = perform_backup(db_path, dest_path, gbak_path, db_user, db_pass, retention_days)
    
    if success:
        log(f"Backup concluído: {msg}", "SUCESSO")
    else:
        log(f"Falha ao realizar backup: {msg}", "ERRO")
        
        # Se a opção remota estiver configurada com um usuário, tenta enviar um alerta por e-mail para o cliente
        remote_user = config.get("remote_user", "").strip()
        
        if remote_user != "":
            try:
                from remote_sender import send_alert_email, unobscure_password
                
                remote_host = config.get("remote_host", "smtp.gmail.com")
                enc_pass = config.get("remote_pass", "")
                remote_pass = unobscure_password(enc_pass)
                
                send_alert_email(remote_host, remote_user, remote_pass, msg)
            except Exception as e_alert:
                log(f"Falha ao tentar enviar e-mail de alerta de erro: {e_alert}", "ERRO")

if __name__ == "__main__":
    main()
