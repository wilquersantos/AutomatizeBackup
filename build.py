import sys
import os
import subprocess
import shutil
from dotenv import load_dotenv
from cryptography.fernet import Fernet

# Precisamos do gerador de chaves idêntico ao security_template
import base64
import hashlib

def _generate_dynamic_key():
    p1 = "QXV0b21hdGl6ZQ=="
    p2 = "QmFja3Vw"
    p3 = "MjAyNg=="
    c = base64.b64decode(p1).decode() + base64.b64decode(p2).decode() + base64.b64decode(p3).decode()
    m = hashlib.sha256()
    m.update(c.encode('utf-8'))
    m.update(b'SALT_DE_SEGURANCA_AVANCADA_W_O')
    return base64.urlsafe_b64encode(m.digest())

def encrypt_value(value):
    if not value: return ""
    f = Fernet(_generate_dynamic_key())
    return f.encrypt(value.encode()).decode()

def main():
    if len(sys.argv) < 2 or sys.argv[1] not in ["--pro", "--basic"]:
        print("Uso: python build.py --pro  OU  python build.py --basic")
        sys.exit(1)

    is_pro = sys.argv[1] == "--pro"
    
    # Carregar env do dev
    load_dotenv('.env.developer')
    
    db_user = os.getenv("DB_USER", "SYSDBA")
    db_pass = os.getenv("DB_PASS", "admin2517")
    
    dp_app_key = os.getenv("DROPBOX_APP_KEY", "") if is_pro else ""
    dp_app_secret = os.getenv("DROPBOX_APP_SECRET", "") if is_pro else ""
    dp_refresh = os.getenv("DROPBOX_REFRESH_TOKEN", "") if is_pro else ""

    print("Criptografando credenciais para o código fonte...")
    enc_db_user = encrypt_value(db_user)
    enc_db_pass = encrypt_value(db_pass)
    
    enc_app_key = encrypt_value(dp_app_key)
    enc_app_secret = encrypt_value(dp_app_secret)
    enc_refresh = encrypt_value(dp_refresh)

    # Lendo o template
    with open("security_template.py", "r", encoding="utf-8") as f:
        template = f.read()

    # Substituindo
    template = template.replace('"ENC_DB_USER_PLACEHOLDER"', f'"{enc_db_user}"')
    template = template.replace('"ENC_DB_PASS_PLACEHOLDER"', f'"{enc_db_pass}"')
    template = template.replace('"ENC_DROPBOX_APP_KEY_PLACEHOLDER"', f'"{enc_app_key}"')
    template = template.replace('"ENC_DROPBOX_APP_SECRET_PLACEHOLDER"', f'"{enc_app_secret}"')
    template = template.replace('"ENC_DROPBOX_REFRESH_TOKEN_PLACEHOLDER"', f'"{enc_refresh}"')

    # Gravando o módulo que será compilado
    with open("security.py", "w", encoding="utf-8") as f:
        f.write(template)

    # --- Controle de Versão ---
    version_file = "version.txt"
    if not os.path.exists(version_file):
        with open(version_file, "w", encoding="utf-8") as vf:
            vf.write("1.0.0")
            
    with open(version_file, "r", encoding="utf-8") as vf:
        current_version = vf.read().strip()
        
    parts = current_version.split(".")
    if len(parts) == 3:
        # Incrementa o patch (último número)
        parts[2] = str(int(parts[2]) + 1)
        new_version = ".".join(parts)
    else:
        new_version = "1.0.1"
        
    with open(version_file, "w", encoding="utf-8") as vf:
        vf.write(new_version)
        
    # Gera o arquivo version.py para o main.py importar
    with open("version.py", "w", encoding="utf-8") as vf:
        vf.write(f'__version__ = "{new_version}"\n')
        
    print(f"Versão atualizada para: {new_version}")
    # ---------------------------

    print(f"Iniciando compilação pelo PyInstaller (Modo: {'PRO' if is_pro else 'BASIC'})...")
    
    # Opcional: Modificar o .spec se necessário. Vamos rodar um comando direto.
    # main.py é o entry point
    exe_name = "AutomatizeBackup_PRO" if is_pro else "AutomatizeBackup_BASIC"
    icon_path = "backup-do-servidor.ico"
    
    cmd = [
        "pyinstaller", 
        "--noconfirm",
        "--onefile", 
        "--windowed", 
        "--name", exe_name,
        "--icon", icon_path,
        "--add-data", "backup-do-servidor.ico;.",
        "main.py"
    ]
    
    try:
        subprocess.run(cmd, check=True)
        print(f"Sucesso! O executável foi gerado na pasta 'dist/{exe_name}'.")
    except subprocess.CalledProcessError as e:
        print("Erro ao executar PyInstaller:", e)
    finally:
        # Apagamos o security.py para não deixar senhas compiláveis na pasta
        if os.path.exists("security.py"):
            os.remove("security.py")
            print("security.py removido por segurança.")

if __name__ == "__main__":
    main()
