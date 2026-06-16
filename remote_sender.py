import os
import smtplib
from email.message import EmailMessage
import ftplib
import base64
from logger import log_event as log

def obscure_password(password):
    if not password: return ""
    b64 = base64.b64encode(password.encode('utf-8')).decode('utf-8')
    # Inverte a string pra não ser um Base64 óbvio a olho nu
    return f"OBSC:{b64[::-1]}"

def unobscure_password(obscured):
    if not obscured: return ""
    if obscured.startswith("OBSC:"):
        try:
            b64 = obscured[5:][::-1]
            return base64.b64decode(b64).decode('utf-8')
        except:
            return ""
    return obscured

def split_file(filepath, chunk_mb):
    """Fatia o arquivo em partes de N MB e retorna a lista de partes."""
    chunk_size = chunk_mb * 1024 * 1024
    parts = []
    
    file_size = os.path.getsize(filepath)
    if file_size <= chunk_size:
        return [filepath]
        
    log(f"Fatiando arquivo {os.path.basename(filepath)} em partes de {chunk_mb} MB...", "INFO")
    
    with open(filepath, 'rb') as f:
        part_num = 1
        while True:
            chunk = f.read(chunk_size)
            if not chunk:
                break
            part_name = f"{filepath}.part{part_num}"
            with open(part_name, 'wb') as pf:
                pf.write(chunk)
            parts.append(part_name)
            part_num += 1
            
    log(f"Arquivo fatiado em {len(parts)} partes.", "INFO")
    return parts

def send_via_smtp(parts, host, user, password, original_filename):
    log(f"Iniciando envio por SMTP para {user} (Servidor: {host})", "INFO")
    total = len(parts)
    try:
        server = smtplib.SMTP(host, 587)
        server.starttls()
        server.login(user, password)
        
        for idx, part_path in enumerate(parts, 1):
            msg = EmailMessage()
            msg['Subject'] = f"[Backup] {original_filename} - Parte {idx} de {total}"
            msg['From'] = user
            msg['To'] = user
            msg.set_content(f"Segue em anexo a parte {idx} de {total} do backup {original_filename}.\nPara restaurar, faça o download e junte todas as partes.")
            
            part_name = os.path.basename(part_path)
            with open(part_path, 'rb') as f:
                content = f.read()
                
            msg.add_attachment(content, maintype='application', subtype='octet-stream', filename=part_name)
            
            server.send_message(msg)
            log(f"Parte {idx}/{total} enviada com sucesso por E-mail.", "INFO")
            
        server.quit()
        log("Envio SMTP concluído com sucesso.", "SUCESSO")
        return True, "Enviado por E-mail com sucesso."
    except Exception as e:
        log(f"Erro no envio SMTP: {e}", "ERRO")
        return False, f"Erro SMTP: {e}"



def process_remote_send(filepath, protocol, host, user, password, split_option):
    if not os.path.exists(filepath):
        return False, "Arquivo de backup não encontrado."
        
    chunk_mb = 0
    if "5 MB" in split_option: chunk_mb = 5
    elif "10 MB" in split_option: chunk_mb = 10
    elif "20 MB" in split_option: chunk_mb = 20
    
    parts = [filepath]
    if chunk_mb > 0:
        try:
            parts = split_file(filepath, chunk_mb)
        except Exception as e:
            return False, f"Erro ao fatiar arquivo: {e}"
            
    original_filename = os.path.basename(filepath)
    
    if protocol == "SMTP (E-mail)":
        return send_via_smtp(parts, host, user, password, original_filename)
    else:
        return False, "Protocolo desconhecido."

def test_connection(protocol, host, user, password):
    if protocol == "SMTP (E-mail)":
        try:
            server = smtplib.SMTP(host, 587)
            server.starttls()
            server.login(user, password)
            
            msg = EmailMessage()
            msg['Subject'] = "[Backup] Teste de Configuração SMTP"
            msg['From'] = user
            msg['To'] = user
            msg.set_content("Teste de configuração SMTP concluído com sucesso! Seu aplicativo está pronto para enviar backups.")
            
            server.send_message(msg)
            server.quit()
            return True, "E-mail de teste enviado com sucesso! Verifique sua caixa de entrada."
        except Exception as e:
            return False, f"Erro ao testar SMTP:\n{e}"
    return False, "Protocolo inválido."

def send_alert_email(host, user, password, error_msg):
    log(f"Iniciando envio de alerta de erro por E-mail para {user}", "INFO")
    try:
        server = smtplib.SMTP(host, 587)
        server.starttls()
        server.login(user, password)
        
        msg = EmailMessage()
        msg['Subject'] = "[Aviso do Sistema] Verificação de Rotina Necessária"
        msg['From'] = user
        msg['To'] = user
        
        corpo = (
            "Olá,\n\n"
            "O sistema automático de rotina de banco de dados encontrou uma situação que "
            "precisa de uma verificação rápida. Não é motivo para grande alarde, mas "
            "solicitamos que você entre em contato com o suporte do sistema assim que possível "
            "para que possamos conferir se está tudo certinho.\n\n"
            "Atenciosamente,\n"
            "Sistema Automatize Backup"
        )
        msg.set_content(corpo)
        
        server.send_message(msg)
        server.quit()
        log("E-mail de alerta enviado com sucesso.", "SUCESSO")
        return True, "Alerta enviado."
    except Exception as e:
        log(f"Erro ao enviar alerta por e-mail: {e}", "ERRO")
        return False, str(e)

