import os, getpass, subprocess, sys
from pathlib import Path
os.environ['MAINTAINIQ_MYSQL_PASSWORD']=getpass.getpass('MySQL password: ')
raise SystemExit(subprocess.call([sys.executable,'-m','streamlit','run',str(Path(__file__).with_name('app.py')),'--server.address','127.0.0.1']))
