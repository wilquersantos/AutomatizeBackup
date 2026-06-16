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
try:
    import security
except ImportError:
    pass # Falha suave caso não encontre o módulo de segurança

def upload_to_dropbox(file_path, db_name, dest_folder="/Backups_Sistema"):
    """
    Faz o upload do arquivo para o Dropbox usando a API.
    Retorna True se sucesso, ou False e o erro se falhar.
    """
    import base64
    
    try:
        app_key, app_secret, refresh_token = security.get_dropbox_credentials()
        if not app_key:
            return False, "Versão Básica: O upload para o Dropbox não está disponível nesta versão."
    except Exception:
        return False, "Erro de Segurança: Credenciais não embutidas. O uso de arquivos externos como .env foi removido por segurança."
        
    dropbox_token = None
    
    try:
        # Tenta conectar usando Refresh Token (longa duração)
        if refresh_token and app_key and app_secret:
            dbx = dropbox.Dropbox(
                app_key=app_key,
                app_secret=app_secret,
                oauth2_refresh_token=refresh_token,
                timeout=900
            )
        # Tenta conectar usando Token simples (dura 4h)
        elif dropbox_token and len(dropbox_token) > 20:
            dbx = dropbox.Dropbox(dropbox_token, timeout=900)
        else:
            return False, "Credenciais do Dropbox não configuradas"
            
        file_name = os.path.basename(file_path)
        dropbox_path = f"{dest_folder}/{file_name}"
        
        file_size = os.path.getsize(file_path)
        CHUNK_SIZE = 8 * 1024 * 1024  # 8 MB chunks
        
        with open(file_path, "rb") as f:
            if file_size <= CHUNK_SIZE:
                dbx.files_upload(f.read(), dropbox_path, mode=dropbox.files.WriteMode("overwrite"))
            else:
                upload_session_start_result = dbx.files_upload_session_start(f.read(CHUNK_SIZE))
                cursor = dropbox.files.UploadSessionCursor(
                    session_id=upload_session_start_result.session_id,
                    offset=f.tell()
                )
                commit = dropbox.files.CommitInfo(path=dropbox_path, mode=dropbox.files.WriteMode("overwrite"))
                
                while f.tell() < file_size:
                    if (file_size - f.tell()) <= CHUNK_SIZE:
                        dbx.files_upload_session_finish(f.read(CHUNK_SIZE), cursor, commit)
                    else:
                        dbx.files_upload_session_append_v2(f.read(CHUNK_SIZE), cursor)
                        cursor.offset = f.tell()
        # --- Limpeza de backups antigos no Dropbox (manter apenas 3 por CNPJ) ---
        try:
            # Lista todos os arquivos na pasta de destino no Dropbox
            result = dbx.files_list_folder(dest_folder)
            files = [entry for entry in result.entries if isinstance(entry, dropbox.files.FileMetadata)]
            
            # Filtra os arquivos que pertencem à mesma empresa (CNPJ/NOME_FANTASIA)
            empresa_files = [f for f in files if f.name.startswith(f"{db_name}_")]
            
            # Ordena do mais novo para o mais velho, usando a data de modificação no servidor
            empresa_files.sort(key=lambda x: x.server_modified, reverse=True)
            
            # Se houver mais de 3 arquivos dessa empresa, exclui os mais antigos
            if len(empresa_files) > 3:
                for old_file in empresa_files[3:]:
                    dbx.files_delete_v2(old_file.path_lower)
        except Exception as e_clean:
            return True, f"Enviado para o Dropbox. (Aviso: Não foi possível limpar os antigos: {e_clean})"
        # ---------------------------------------------------------------
            
        return True, "Enviado para o Dropbox com sucesso (mantendo os 3 mais recentes desta empresa)."
    except Exception as e:
        return False, f"Erro no upload para o Dropbox: {str(e)}"

def get_empresa_info(db_path, db_user, db_pass, gbak_path=None):
    try:
        if gbak_path and os.path.exists(gbak_path):
            fb_dir = os.path.dirname(gbak_path)
            dll_path = os.path.join(fb_dir, "fbclient.dll")
            if os.path.exists(dll_path):
                try:
                    fdb.load_api(dll_path)
                except Exception:
                    pass

        dsn = db_path
        # Remove a obrigatoriedade do localhost: para permitir conexão embedded/XNET na cópia temp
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
            nome_fantasia = nome_fantasia.replace(" ", "_")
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
    # 0. Tenta o caminho padrão do SyndPonto
    syndponto_path = "C:\\SyndPonto\\Firebird\\Firebird-3.0.10_64\\gbak.exe"
    if os.path.exists(syndponto_path):
        return syndponto_path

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
                    
    # Retorna o padrão hardcoded se não achar em lugar nenhum, para já vir preenchido na tela
    return syndponto_path

def validate_database(db_path, gbak_path, db_user, db_pass):
    """
    Executa o gfix para validar se há corrupção no banco de dados.
    """
    gfix_path = gbak_path.lower().replace("gbak.exe", "gfix.exe")
    if not os.path.exists(gfix_path):
        return True, ""
        
    command = [
        gfix_path,
        "-v", "-full",
        "-user", db_user,
        "-pass", db_pass,
        db_path
    ]
    
    startupinfo = None
    if os.name == 'nt':
        startupinfo = subprocess.STARTUPINFO()
        startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW

    try:
        result = subprocess.run(
            command, 
            stdout=subprocess.PIPE, 
            stderr=subprocess.PIPE,
            text=True,
            startupinfo=startupinfo
        )
        
        output = (result.stdout + result.stderr).lower()
        
        # Se houver erro de lock (banco em uso), não podemos afirmar que está corrompido
        if "lock conflict" in output or "object is in use" in output or "lock on database" in output:
            return True, "Validação ignorada (banco em uso)."
            
        # Verifica se há menção a erros de validação ou corrupção
        if "error" in output or "corrupt" in output or "validation errors" in output:
            return False, f"Banco de dados possivelmente corrompido. Validação falhou.\nDetalhes do gfix:\n{result.stdout}\n{result.stderr}"
            
        return True, ""
    except Exception as e:
        # Se falhar a chamada do gfix, não impede o backup
        return True, ""

def perform_backup(db_path, dest_path, gbak_path, db_user, db_pass, retention_days=0):
    if not all([db_path, dest_path, gbak_path, db_user, db_pass]):
        raise ValueError("Todos os campos devem estar preenchidos para realizar o backup.")

    if not os.path.exists(db_path):
        raise FileNotFoundError(f"Banco de dados não encontrado: {db_path}")
        
    # A validação será feita na cópia do banco
    
    if not os.path.exists(dest_path):
        os.makedirs(dest_path)

    # Nomes iniciais
    timestamp = datetime.datetime.now().strftime("%d-%m-%Y_%H-%M-%S")
    base_stem = Path(db_path).stem
    
    # 1. Copiar o banco de dados original para um arquivo temporário
    temp_fdb_name = f"temp_copy_{base_stem}_{timestamp}.fdb"
    temp_fdb_path = os.path.join(dest_path, temp_fdb_name)
    
    try:
        shutil.copy2(db_path, temp_fdb_path)
    except Exception as e:
        return False, f"Erro ao copiar o banco original:\n{str(e)}"
        
    # --- Buscar nome da empresa usando a CÓPIA (conforme solicitado para não tocar no db em produção) ---
    db_name = get_empresa_info(temp_fdb_path, db_user, db_pass, gbak_path)
    if not db_name:
        db_name = base_stem
        
    # --- Nova etapa: Validação de Corrupção na cópia ---
    is_valid, validation_msg = validate_database(temp_fdb_path, gbak_path, db_user, db_pass)
    if not is_valid:
        if os.path.exists(temp_fdb_path):
            os.remove(temp_fdb_path)
        return False, validation_msg
    # ------------------------------------------
    
    temp_gbak_name = f"{db_name}_{timestamp}.gbak"
    temp_gbak_path = os.path.join(dest_path, temp_gbak_name)
    
    zip_name = f"{db_name}_{timestamp}.zip"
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
                    if filename.endswith(".zip") and re.search(r'_\d{2}-\d{2}-\d{4}_\d{2}-\d{2}-\d{2}\.zip$', filename):
                        filepath = os.path.join(dest_path, filename)
                        file_time = datetime.datetime.fromtimestamp(os.path.getmtime(filepath))
                        if file_time < cutoff_date:
                            os.remove(filepath)
        except Exception:
            pass # Ignorar erros na remoção de backups antigos

        # 6. Upload automático para Dropbox
        dropbox_msg = ""
        success_db, msg_db = upload_to_dropbox(zip_path, db_name)
        if success_db:
            dropbox_msg = "\n[+] " + msg_db
        else:
            dropbox_msg = "\n[-] Aviso Dropbox: " + msg_db

        # 7. Envio Remoto (SMTP/FTP)
        remote_msg = ""
        try:
            import configparser
            import sys
            def get_app_dir_local():
                if getattr(sys, 'frozen', False): return os.path.dirname(sys.executable)
                return os.path.dirname(os.path.abspath(__file__))
            
            CONFIG_FILE_LOCAL = os.path.join(get_app_dir_local(), "AutoBkp", "config.ini")
            if os.path.exists(CONFIG_FILE_LOCAL):
                parser = configparser.ConfigParser()
                parser.read(CONFIG_FILE_LOCAL, encoding='utf-8')
                if 'Settings' in parser:
                    conf = dict(parser['Settings'])
                    if conf.get("remote_user", "").strip() != "":
                        from remote_sender import process_remote_send
                        
                        remote_host = conf.get("remote_host", "smtp.gmail.com")
                        remote_user = conf.get("remote_user", "")
                        enc_pass = conf.get("remote_pass", "")
                        
                        from remote_sender import unobscure_password
                        remote_pass = unobscure_password(enc_pass)
                        
                        remote_split = conf.get("remote_split", "Único (Não dividir)")
                        
                        succ_rem, msg_rem = process_remote_send(
                            zip_path,
                            "SMTP (E-mail)",
                            remote_host,
                            remote_user,
                            remote_pass,
                            remote_split
                        )
                        if succ_rem:
                            remote_msg = "\n[+] " + msg_rem
                        else:
                            remote_msg = "\n[-] Falha Envio Remoto: " + msg_rem
        except Exception as e:
            remote_msg = f"\n[-] Erro Envio Remoto: {str(e)}"

        return True, f"Backup concluído com sucesso:\n{zip_path}{dropbox_msg}{remote_msg}"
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
        final_dest = dest_fdb_path
        if not (final_dest.startswith("localhost:") or final_dest.startswith("127.0.0.1:")):
            final_dest = f"localhost:{final_dest}"
            
        startupinfo = None
        if os.name == 'nt':
            startupinfo = subprocess.STARTUPINFO()
            startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW

        # 1. Forçar o fechamento de conexões ativas com gfix
        gfix_path = gbak_path.lower().replace("gbak.exe", "gfix.exe")
        if os.path.exists(gfix_path):
            gfix_cmd = [
                gfix_path,
                "-user", db_user,
                "-pass", db_pass,
                final_dest,
                "-shut", "full",
                "-force", "0"
            ]
            subprocess.run(gfix_cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, startupinfo=startupinfo)
            
        # 2. Executar restauração
        command = [
            gbak_path,
            "-rep",
            "-user", db_user,
            "-pass", db_pass,
            gbak_to_restore,
            final_dest
        ]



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

