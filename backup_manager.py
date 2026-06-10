import os
import subprocess
import zipfile
import datetime
import shutil
from pathlib import Path
import dropbox
import fdb
import re
from dotenv import load_dotenv

# Carregar variáveis de ambiente do .env
load_dotenv()

def upload_to_dropbox(file_path, dest_folder="/Backups_Sistema"):
    """
    Faz o upload do arquivo para o Dropbox usando a API.
    Retorna True se sucesso, ou False e o erro se falhar.
    """
    dropbox_token = os.getenv("DROPBOX_TOKEN")
    if not dropbox_token or len(dropbox_token) < 20:
        return False, "Token do Dropbox inválido ou não configurado no .env"
    
    try:
        dbx = dropbox.Dropbox(dropbox_token, timeout=900)
        file_name = os.path.basename(file_path)
        dropbox_path = f"{dest_folder}/{file_name}"
        
        with open(file_path, "rb") as f:
            dbx.files_upload(f.read(), dropbox_path, mode=dropbox.files.WriteMode("overwrite"))
            
        return True, "Enviado para o Dropbox com sucesso."
    except Exception as e:
        return False, f"Erro no upload: {str(e)}"

def get_empresa_info(db_path, db_user, db_pass):
    try:
        dsn = db_path
        if not (dsn.startswith("localhost:") or dsn.startswith("127.0.0.1:")):
            dsn = f"localhost:{db_path}"
        con = fdb.connect(dsn=dsn, user=db_user, password=db_pass)
        cur = con.cursor()
        cur.execute("SELECT FIRST 1 NOME_FANTASIA, CNPJ FROM EMPRESA")
        row = cur.fetchone()
        con.close()
        
        if row:
            nome_fantasia = str(row[0]).strip() if row[0] else ""
            cnpj = str(row[1]).strip() if row[1] else ""
            
            # Limpar caracteres não permitidos e pontuações do CNPJ
            nome_fantasia = re.sub(r'[\\/*?:"<>|]', "", nome_fantasia).strip()
            cnpj = re.sub(r'[^\d]', "", cnpj)
            
            if nome_fantasia and cnpj:
                return f"{nome_fantasia}_{cnpj}"
            elif nome_fantasia:
                return nome_fantasia
            elif cnpj:
                return cnpj
    except Exception as e:
        print(f"Aviso: Nao foi possivel buscar nome da empresa no banco: {e}")
    return ""

def find_gbak():
    # 1. Tenta achar no PATH do Windows
    path_gbak = shutil.which("gbak")
    if path_gbak:
        return path_gbak

    # 2. Tenta achar nos diretórios padrão de instalação do Firebird
    program_files = os.environ.get("ProgramFiles", "C:\\Program Files")
    program_files_x86 = os.environ.get("ProgramFiles(x86)", "C:\\Program Files (x86)")
    
    search_dirs = [program_files, program_files_x86]
    
    for base_dir in search_dirs:
        fb_dir = os.path.join(base_dir, "Firebird")
        if os.path.exists(fb_dir):
            for root, dirs, files in os.walk(fb_dir):
                if "gbak.exe" in (f.lower() for f in files):
                    return os.path.join(root, "gbak.exe")
                    
    return ""

def perform_backup(db_path, dest_path, gbak_path, db_user, db_pass, retention_days=0):
    if not all([db_path, dest_path, gbak_path, db_user, db_pass]):
        raise ValueError("Todos os campos devem estar preenchidos para realizar o backup.")

    if not os.path.exists(db_path):
        raise FileNotFoundError(f"Banco de dados não encontrado: {db_path}")
    
    if not os.path.exists(dest_path):
        os.makedirs(dest_path)

    # Nomes dos arquivos
    timestamp = datetime.datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
    db_name = get_empresa_info(db_path, db_user, db_pass)
    if not db_name:
        db_name = Path(db_path).stem
    
    # 1. Copiar o banco de dados original para um arquivo temporário
    temp_fdb_name = f"temp_copy_{db_name}_{timestamp}.fdb"
    temp_fdb_path = os.path.join(dest_path, temp_fdb_name)
    
    try:
        shutil.copy2(db_path, temp_fdb_path)
    except Exception as e:
        return False, f"Erro ao copiar o banco original:\n{str(e)}"
    
    temp_gbak_name = f"{db_name}_{timestamp}.gbak"
    temp_gbak_path = os.path.join(dest_path, temp_gbak_name)
    
    zip_name = f"{db_name}_backup_{timestamp}.zip"
    zip_path = os.path.join(dest_path, zip_name)

    # 2. Executar gbak usando a CÓPIA do banco
    command = [
        gbak_path,
        "-b",
        "-user", db_user,
        "-pass", db_pass,
        temp_fdb_path,
        temp_gbak_path
    ]

    try:
        # Roda o comando gbak e espera terminar. Ocultar janela no Windows.
        startupinfo = None
        if os.name == 'nt':
            startupinfo = subprocess.STARTUPINFO()
            startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW

        result = subprocess.run(
            command, 
            stdout=subprocess.PIPE, 
            stderr=subprocess.PIPE,
            text=True,
            startupinfo=startupinfo
        )
        
        if result.returncode != 0:
            raise RuntimeError(f"Erro no gbak:\n{result.stderr}")

        # 2. Compactar o arquivo .gbak num .zip
        with zipfile.ZipFile(zip_path, 'w', zipfile.ZIP_DEFLATED) as zipf:
            zipf.write(temp_gbak_path, arcname=temp_gbak_name)

        # 3. Remover o .gbak temporário
        if os.path.exists(temp_gbak_path):
            os.remove(temp_gbak_path)

        # 4. Remover a cópia temporária do .fdb
        if os.path.exists(temp_fdb_path):
            os.remove(temp_fdb_path)

        # 5. Remover backups antigos (retenção)
        try:
            retention_days = int(retention_days)
            if retention_days > 0:
                now = datetime.datetime.now()
                cutoff_date = now - datetime.timedelta(days=retention_days)
                for filename in os.listdir(dest_path):
                    if filename.endswith(".zip") and "_backup_" in filename:
                        filepath = os.path.join(dest_path, filename)
                        file_time = datetime.datetime.fromtimestamp(os.path.getmtime(filepath))
                        if file_time < cutoff_date:
                            os.remove(filepath)
        except Exception:
            pass # Ignorar erros na remoção de backups antigos

        # 6. Upload automático para Dropbox
        dropbox_msg = ""
        success_db, msg_db = upload_to_dropbox(zip_path)
        if success_db:
            dropbox_msg = "\n[+] " + msg_db
        else:
            dropbox_msg = "\n[-] Aviso Dropbox: " + msg_db

        return True, f"Backup concluído com sucesso:\n{zip_path}{dropbox_msg}"
    except Exception as e:
        # Tentar limpar arquivos temporários em caso de erro
        if 'temp_fdb_path' in locals() and os.path.exists(temp_fdb_path):
            os.remove(temp_fdb_path)
        if 'temp_gbak_path' in locals() and os.path.exists(temp_gbak_path):
            os.remove(temp_gbak_path)
        return False, str(e)

def perform_restore(src_path, dest_fdb_path, gbak_path, db_user, db_pass):
    if not all([src_path, dest_fdb_path, gbak_path, db_user, db_pass]):
        raise ValueError("Todos os campos devem estar preenchidos para realizar a restauração.")

    if not os.path.exists(src_path):
        raise FileNotFoundError(f"Arquivo de origem não encontrado: {src_path}")
    
    # Criar pasta de destino se não existir
    dest_dir = os.path.dirname(dest_fdb_path)
    if dest_dir and not os.path.exists(dest_dir):
        os.makedirs(dest_dir)

    is_zip = src_path.lower().endswith(".zip")
    temp_dir = dest_dir if dest_dir else "."
    gbak_to_restore = src_path
    extracted_path = None

    try:
        if is_zip:
            with zipfile.ZipFile(src_path, 'r') as zipf:
                # Procura o primeiro arquivo .gbak no zip
                gbak_files = [f for f in zipf.namelist() if f.lower().endswith(".gbak")]
                if not gbak_files:
                    return False, "Nenhum arquivo .gbak encontrado dentro do ZIP."
                
                extracted_filename = gbak_files[0]
                zipf.extract(extracted_filename, path=temp_dir)
                gbak_to_restore = os.path.join(temp_dir, extracted_filename)
                extracted_path = gbak_to_restore

        # Executar gbak para restaurar (-rep)
        command = [
            gbak_path,
            "-rep",
            "-user", db_user,
            "-pass", db_pass,
            gbak_to_restore,
            dest_fdb_path
        ]

        startupinfo = None
        if os.name == 'nt':
            startupinfo = subprocess.STARTUPINFO()
            startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW

        result = subprocess.run(
            command, 
            stdout=subprocess.PIPE, 
            stderr=subprocess.PIPE,
            text=True,
            startupinfo=startupinfo
        )
        
        if result.returncode != 0:
            raise RuntimeError(f"Erro no gbak ao restaurar:\n{result.stderr}")

        # Limpar arquivo extraído
        if extracted_path and os.path.exists(extracted_path):
            os.remove(extracted_path)

        return True, f"Restauração concluída com sucesso:\n{dest_fdb_path}"

    except Exception as e:
        if extracted_path and os.path.exists(extracted_path):
            os.remove(extracted_path)
        return False, str(e)

