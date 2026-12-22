"""Configure existing sample accounts for demo. Run only with group authorization."""
import db, os, getpass

def main():
    os.environ['MAINTAINIQ_MYSQL_PASSWORD'] = getpass.getpass('MySQL database password: ')
    db.init()
    print('Existing sample accounts:')
    for r in db.rows("SELECT u.email,u.role,t.technician_id FROM app_user u LEFT JOIN technician t ON t.user_id=u.user_id WHERE u.is_active=1 AND (u.role='ADMINISTRATOR' OR (u.role='TECHNICIAN' AND t.technician_id IS NOT NULL)) ORDER BY u.role,u.user_id"):
        print(r['email'],r['role'],r['technician_id'] or '')
    print('This resets ONLY the selected existing account password. Use sample accounts with group permission.')
    email=input('Email of sample account to configure: ').strip()
    if input('Type RESET to confirm: ')!='RESET': return
    pw=getpass.getpass('New application password (10+ characters): ')
    if pw!=getpass.getpass('Confirm application password: '): raise ValueError('Passwords do not match.')
    print('Password configured for',db.set_demo_password(email,pw))
if __name__=='__main__':
    try: main()
    except (db.Error,ValueError) as e: print('Failed:',e); raise SystemExit(1)
