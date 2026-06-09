import json
import os
import sys
import datetime
from backup_manager import perform_backup

CONFIG_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "config.json")
LOG_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "backup_log.txt")

def log(msg):
    with open(LOG_FILE, "a", encoding="utf-8") as f:
        f.write(f"[{datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] {msg}\n")

def main():
    if not os.path.exists(CONFIG_FILE):
        log("Erro: Arquivo config.json não encontrado. Configure pelo aplicativo primeiro.")
        return

    try:
        with open(CONFIG_FILE, 'r', encoding='utf-8') as f:
            config = json.load(f)
    except Exception as e:
        log(f"Erro ao ler config.json: {str(e)}")
        return

    db_path = config.get("db_path", "")
    dest_path = config.get("dest_path", "")
    gbak_path = config.get("gbak_path", "")
    retention_days = config.get("retention_days", 7)
    
    import base64
    db_user = base64.b64decode("U1lTREJB").decode()
    db_pass = base64.b64decode("YWRtaW4yNTE3").decode()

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
