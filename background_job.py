import configparser
import os
import sys
import datetime
from backup_manager import perform_backup

CONFIG_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "config.ini")
LOG_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "backup_log.txt")

def log(msg):
    with open(LOG_FILE, "a", encoding="utf-8") as f:
        f.write(f"[{datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] {msg}\n")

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
    
    from dotenv import load_dotenv
    import os
    load_dotenv()
    db_user = os.getenv("DB_USER", "SYSDBA")
    db_pass = os.getenv("DB_PASS", "masterkey")

    if not all([db_path, dest_path, gbak_path]):
        log("Erro: Configurações incompletas no config.json.")
        return

    log(f"Iniciando backup em segundo plano do banco: {db_path}")
    
    success, msg = perform_backup(db_path, dest_path, gbak_path, db_user, db_pass, retention_days)
    
    if success:
        log(f"Sucesso: {msg}")
    else:
        log(f"Falha: {msg}")

if __name__ == "__main__":
    main()
