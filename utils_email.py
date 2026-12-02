"""Gmail SMTP helpers. Credentials and recipient can be configured by an admin in-app."""
import smtplib
from email.message import EmailMessage
from flask import current_app
from models import AppSetting


def _value(key, env_name=None, default=''):
    row=AppSetting.query.filter_by(key=key).first()
    if row and row.value:
        if row.value.startswith('enc:'):
            import base64,hashlib
            from cryptography.fernet import Fernet
            digest=hashlib.sha256(str(current_app.config.get('SECRET_KEY','')).encode()).digest()
            return Fernet(base64.urlsafe_b64encode(digest)).decrypt(row.value[4:].encode()).decode()
        return row.value
    import os
    env_name=env_name or key
    if env_name=='SMTP_RECEPIENT': return os.getenv('SMTP_RECIPIENT',os.getenv('SMTP_RECEPIENT',default))
    return os.getenv(env_name, default)


def send_configured_email(to_email, subject, body, attachments=None):
    sender=_value('SMTP_USER','SMTP_USER')
    password=_value('SMTP_PASS','SMTP_PASS').replace(' ','')
    if not sender or not password:
        raise RuntimeError('Gmail sender/app password is not configured in Café Settings.')
    if not to_email:
        raise RuntimeError('Email recipient is not configured.')
    msg=EmailMessage(); msg['From']=sender; msg['To']=to_email; msg['Subject']=subject; msg.set_content(body)
    for filename,content,mimetype in attachments or []:
        maintype,subtype=(mimetype.split('/',1) if mimetype and '/' in mimetype else ('application','octet-stream'))
        msg.add_attachment(content,maintype=maintype,subtype=subtype,filename=filename)
    with smtplib.SMTP('smtp.gmail.com',587,timeout=30) as server:
        server.ehlo(); server.starttls(); server.ehlo(); server.login(sender,password); server.send_message(msg)
    return True


def send_email(to_email=None, subject=None, body=None, attachments=None):
    """Compatibility wrapper for older reports; recipient comes from admin settings."""
    if to_email is None:
        to_email=_value('REPORT_RECIPIENT','SMTP_RECEPIENT')
    return send_configured_email(to_email,subject or 'CK Coffee Shop Report',body or '',attachments)


def send_excel_report(subject, to_email, df, filename='report.xlsx'):
    from io import BytesIO
    import pandas as pd
    output=BytesIO()
    with pd.ExcelWriter(output,engine='openpyxl') as writer: df.to_excel(writer,index=False)
    output.seek(0)
    return send_configured_email(to_email,subject,f'Attached: {subject}',[(filename,output.read(),'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')])
