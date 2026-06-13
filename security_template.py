import base64
import hashlib
from cryptography.fernet import Fernet

def _generate_dynamic_key():
    # Fragmentos da chave espalhados para dificultar extração por 'strings'
    p1 = "QXV0b21hdGl6ZQ==" # Automatize
    p2 = "QmFja3Vw" # Backup
    p3 = "MjAyNg==" # 2026
    
    # Decodifica e concatena
    c = base64.b64decode(p1).decode() + base64.b64decode(p2).decode() + base64.b64decode(p3).decode()
    
    # Aplica um hash SHA-256 com um salt fixo para gerar os 32 bytes do Fernet
    m = hashlib.sha256()
    m.update(c.encode('utf-8'))
    m.update(b'SALT_DE_SEGURANCA_AVANCADA_W_O')
    
    return base64.urlsafe_b64encode(m.digest())

def _decrypt(ciphertext):
    if not ciphertext or ciphertext.startswith("ENC_"): 
        return ""
    f = Fernet(_generate_dynamic_key())
    try:
        return f.decrypt(ciphertext.encode()).decode()
    except Exception:
        return ""

def get_db_credentials():
    enc_user = "ENC_DB_USER_PLACEHOLDER"
    enc_pass = "ENC_DB_PASS_PLACEHOLDER"
    return _decrypt(enc_user), _decrypt(enc_pass)

def get_dropbox_credentials():
    enc_app_key = "ENC_DROPBOX_APP_KEY_PLACEHOLDER"
    enc_app_secret = "ENC_DROPBOX_APP_SECRET_PLACEHOLDER"
    enc_refresh = "ENC_DROPBOX_REFRESH_TOKEN_PLACEHOLDER"
    
    if not enc_app_key or enc_app_key.startswith("ENC_"):
        return None, None, None
        
    return _decrypt(enc_app_key), _decrypt(enc_app_secret), _decrypt(enc_refresh)

def is_pro_version():
    app_key, _, _ = get_dropbox_credentials()
    return app_key is not None and app_key != ""
