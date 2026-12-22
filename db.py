"""MaintainIQ: operations on the existing BIS698 17-table MariaDB schema."""
import os, hashlib, hmac, secrets, re
from contextlib import contextmanager
from decimal import Decimal
import mysql.connector
Error = mysql.connector.Error
DATABASE = 'maintainiq'
HOST = 'localhost'
USER = 'your_mysql_username'
MANAGERS = ('ADMINISTRATOR','SERVICE_CENTER_STAFF','SHOP_SUPERVISOR')
CLOSED = ('COMPLETED','CANCELLED')
STATES = ('ASSIGNED','IN_PROGRESS','ON_HOLD','COMPLETED')
TABLES = set('app_user assignment building department feedback job_cost location material_used priority_rule service_category service_request shop status_history technician technician_recommendation technician_skill work_log'.split())

def raw_connect():
    pw=os.environ.get('MAINTAINIQ_MYSQL_PASSWORD')
    if pw is None: raise ValueError('Start using launch.py or create_user.py.')
    return mysql.connector.connect(host=HOST,port=3306,user=USER,password=pw,database=DATABASE,connection_timeout=10,charset='utf8mb4')

@contextmanager
def connect():
    cn=raw_connect(); cur=cn.cursor(dictionary=True,buffered=True)
    try:
        yield cur
        cn.commit()
    except BaseException:
        cn.rollback(); raise
    finally:
        cur.close(); cn.close()

def rows(sql, args=()):
    with connect() as c:
        c.execute(sql,args); return c.fetchall()

def one(c,sql,args=()):
    c.execute(sql,args); return c.fetchone()

def init():
    found={x['TABLE_NAME'] for x in rows('SELECT TABLE_NAME FROM information_schema.TABLES WHERE TABLE_SCHEMA=DATABASE() AND TABLE_TYPE=\'BASE TABLE\'')}
    if not TABLES <= found: raise ValueError('Missing tables: '+', '.join(sorted(TABLES-found)))

def password_hash(password):
    if len(password)<10: raise ValueError('Use an application password of at least 10 characters.')
    salt=secrets.token_hex(16); n=600000
    digest=hashlib.pbkdf2_hmac('sha256',password.encode(),bytes.fromhex(salt),n).hex()
    return f'pbkdf2_sha256${n}${salt}${digest}'

def verify_password(password,encoded):
    try:
        kind,n,salt,digest=encoded.split('$'); n=int(n)
        if kind!='pbkdf2_sha256' or not 100000<=n<=2000000: return False
        actual=hashlib.pbkdf2_hmac('sha256',password.encode(),bytes.fromhex(salt),n).hex()
        return hmac.compare_digest(actual,digest)
    except (ValueError,AttributeError,TypeError): return False

ACCOUNT_SQL='SELECT u.user_id,u.email,u.name,u.first_name,u.last_name,u.role,u.is_active,t.technician_id FROM app_user u LEFT JOIN technician t ON t.user_id=u.user_id'
def account(uid):
    r=rows(ACCOUNT_SQL+' WHERE u.user_id=%s AND u.is_active=1',(uid,)); return r[0] if r else None

def authenticate(email,password):
    r=rows('SELECT user_id,password_hash,role,is_active FROM app_user WHERE email=%s',(email.strip().lower(),))
    if not r or not r[0]['is_active'] or r[0]['role'] not in (*MANAGERS,'TECHNICIAN') or not verify_password(password,r[0]['password_hash']): return None
    a=account(r[0]['user_id']); return a if a and (a['role']!='TECHNICIAN' or a['technician_id']) else None

def require(c,actor,manager=False):
    a=one(c,ACCOUNT_SQL+' WHERE u.user_id=%s AND u.is_active=1',(actor['user_id'],))
    if not a or (a['role'] not in MANAGERS and (manager or a['role']!='TECHNICIAN' or not a['technician_id'])): raise ValueError('Operation not permitted.')
    return a

def set_demo_password(email,password):
    """Explicit operator action; no automatic password migration."""
    with connect() as c:
        a=one(c,ACCOUNT_SQL+' WHERE u.email=%s AND u.is_active=1',(email.strip(),))
        if not a or (a['role'] not in MANAGERS and (a['role']!='TECHNICIAN' or not a['technician_id'])): raise ValueError('Choose an active manager or linked technician account.')
        c.execute('UPDATE app_user SET password_hash=%s WHERE user_id=%s',(password_hash(password),a['user_id']))
        return a['name']

REQUEST_SQL="""SELECT r.request_id AS id,CONCAT('R',LPAD(r.request_id,GREATEST(3,CHAR_LENGTH(r.request_id)), '0')) AS request_code,r.requested_for_user_id,r.submitted_by_user_id,r.location_id,r.category_id,b.name AS location,COALESCE(l.room,l.outdoor_area,'') AS room,sc.name AS category,r.description,r.access_notes,r.source_channel,r.urgency_score AS urgency,r.safety_risk_score AS safety,r.impact_score AS impact,r.priority_score,p.priority_name AS priority,r.current_status AS status,r.created_at,r.completed_at,a.assignment_id,a.technician_id,COALESCE(u.name,'Not assigned') AS technician FROM service_request r JOIN location l ON l.location_id=r.location_id JOIN building b ON b.building_id=l.building_id JOIN service_category sc ON sc.category_id=r.category_id JOIN priority_rule p ON p.priority_rule_id=r.priority_rule_id LEFT JOIN assignment a ON a.assignment_id=(SELECT MAX(a2.assignment_id) FROM assignment a2 WHERE a2.request_id=r.request_id AND a2.assignment_status<>'REASSIGNED') LEFT JOIN technician t ON t.technician_id=a.technician_id LEFT JOIN app_user u ON u.user_id=t.user_id"""

def requests(actor):
    return rows(REQUEST_SQL+(' WHERE a.technician_id=%s' if actor['role']=='TECHNICIAN' else '')+' ORDER BY r.request_id', (actor['technician_id'],) if actor['role']=='TECHNICIAN' else ())
def priority(c,u,s,i):
    if any(x not in (1,2,3,4,5) for x in (u,s,i)): raise ValueError('Scores must be 1–5.')
    score=Decimal(int(u))*Decimal('.40')+Decimal(int(s))*Decimal('.35')+Decimal(int(i))*Decimal('.25')
    c.execute('SELECT priority_rule_id FROM priority_rule WHERE %s BETWEEN minimum_score AND maximum_score',(score,)); match=c.fetchall()
    if len(match)!=1: raise ValueError('Priority rules must match each score exactly once.')
    return score,match[0]['priority_rule_id']
def history(c,rid,old,new,uid,reason):
    c.execute('INSERT INTO status_history(request_id,old_status,new_status,changed_by_user_id,changed_at,reason) VALUES (%s,%s,%s,%s,NOW(),%s)',(rid,old,new,uid,reason[:500]))
def resolve_manual_location(c, building_id, location_type, text):
    value = ' '.join(text.split())

    if location_type not in ('Room / Indoor', 'Outdoor Area'):
        raise ValueError('Select a valid location type.')

    field = 'room' if location_type == 'Room / Indoor' else 'outdoor_area'
    limit = 30 if field == 'room' else 100

    if not value or len(value) > limit:
        raise ValueError('Enter a valid room or location.')

    if not one(c, 'SELECT building_id FROM building WHERE building_id=%s FOR UPDATE', (building_id,)):
        raise ValueError('Select an existing building.')

    existing = one(c, f'SELECT location_id FROM location WHERE building_id=%s AND LOWER(TRIM(`{field}`))=LOWER(%s) ORDER BY location_id LIMIT 1 FOR UPDATE', (building_id, value))

    if existing:
        return existing['location_id']

    c.execute(f'INSERT INTO location(building_id,`{field}`) VALUES (%s,%s)', (building_id, value))

    return c.lastrowid
def save_request(actor,location,category,desc,u,s,i,requested_for,channel,notes,rid=None):
    if not desc.strip(): raise ValueError('Enter a description.')
    with connect() as c:
        a=require(c,actor,True); score,rule=priority(c,u,s,i)
        if isinstance(location, tuple):
            location=resolve_manual_location(c,*location)
        if rid:
            old=one(c,'SELECT * FROM service_request WHERE request_id=%s FOR UPDATE',(rid,))
            if not old or old['current_status'] in CLOSED: raise ValueError('Closed request cannot be edited.')
            assigned=one(c,"SELECT assignment_id FROM assignment WHERE request_id=%s AND assignment_status<>'REASSIGNED' LIMIT 1",(rid,))
            if assigned and old['category_id']!=category: raise ValueError('Cannot change an assigned request category.')
            c.execute('UPDATE service_request SET location_id=%s,category_id=%s,description=%s,urgency_score=%s,safety_risk_score=%s,impact_score=%s,priority_score=%s,priority_rule_id=%s,access_notes=%s WHERE request_id=%s',(location,category,desc.strip(),u,s,i,score,rule,notes,rid))
        else:
            c.execute("INSERT INTO service_request(requested_for_user_id,submitted_by_user_id,location_id,category_id,priority_rule_id,source_channel,description,access_notes,urgency_score,safety_risk_score,impact_score,priority_score,current_status) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,'NEW')",(requested_for,a['user_id'],location,category,rule,channel,desc.strip(),notes,u,s,i,score)); rid=c.lastrowid
            history(c,rid,None,'NEW',a['user_id'],'Created in MaintainIQ')
        return rid

TECH_SQL="""SELECT t.technician_id AS id,t.user_id,t.shop_id,t.availability_status,u.name,u.first_name,u.last_name,u.email,u.is_active,COALESCE((SELECT GROUP_CONCAT(sc.name ORDER BY sc.name SEPARATOR ', ') FROM technician_skill ts JOIN service_category sc ON sc.category_id=ts.category_id WHERE ts.technician_id=t.technician_id),'') AS skills,(SELECT COUNT(*) FROM assignment a WHERE a.technician_id=t.technician_id AND a.assignment_status IN ('ASSIGNED','IN_PROGRESS','ON_HOLD')) AS workload FROM technician t JOIN app_user u ON u.user_id=t.user_id"""
def techs(): return rows(TECH_SQL+' ORDER BY u.name,t.technician_id')
def candidates(c,cat):
    c.execute(TECH_SQL+" WHERE u.is_active=1 AND u.role='TECHNICIAN' AND t.availability_status='AVAILABLE' AND t.shop_id IS NOT NULL AND EXISTS(SELECT 1 FROM technician_skill k WHERE k.technician_id=t.technician_id AND k.category_id=%s) ORDER BY workload,u.name,t.technician_id",(cat,)); return c.fetchall()
def recommend(cat):
    with connect() as c: return candidates(c,cat)

def assign(actor,rid,tid):
    with connect() as c:
        a=require(c,actor,True); r=one(c,'SELECT * FROM service_request WHERE request_id=%s FOR UPDATE',(rid,))
        if not r or r['current_status'] in CLOSED: raise ValueError('Closed request cannot be assigned.')
        eligible=candidates(c,r['category_id']); t=next((x for x in eligible if x['id']==tid),None)
        if not t: raise ValueError('Choose a qualified available technician with a shop.')
        old=one(c,"SELECT * FROM assignment WHERE request_id=%s AND assignment_status IN ('ASSIGNED','IN_PROGRESS','ON_HOLD') ORDER BY assignment_id DESC LIMIT 1 FOR UPDATE",(rid,))
        if old and old['technician_id']==tid: raise ValueError('Already assigned to this technician.')
        # Preserve recommendation history; store the workload ranking at assignment time.
        for rank, candidate in enumerate(eligible,1):
            workload=Decimal(100)/Decimal(1+candidate['workload']); workload=workload.quantize(Decimal('.01'))
            score=(Decimal(100)+workload+Decimal(100))/3
            c.execute('INSERT INTO technician_recommendation(request_id,technician_id,recommendation_score,skill_match_score,workload_score,availability_score,rank_position,recommendation_reason) VALUES (%s,%s,%s,100,%s,100,%s,%s)',(rid,candidate['id'],score.quantize(Decimal('.01')),workload,rank,'Qualified and available; ranked by lowest active workload.'))
            if candidate['id']==tid: rec=c.lastrowid
        if old: c.execute("UPDATE assignment SET assignment_status='REASSIGNED' WHERE assignment_id=%s",(old['assignment_id'],))
        c.execute("INSERT INTO assignment(request_id,shop_id,technician_id,approved_by_user_id,recommendation_id,assigned_at,assignment_status) VALUES (%s,%s,%s,%s,%s,NOW(),'ASSIGNED')",(rid,t['shop_id'],tid,a['user_id'],rec))
        c.execute("UPDATE service_request SET current_status='ASSIGNED' WHERE request_id=%s",(rid,)); history(c,rid,r['current_status'],'ASSIGNED',a['user_id'],'Technician assigned or reassigned')

def update_work(actor,rid,status,hours,notes,material='',quantity=1,unit_cost=0,description=None,expected=None):
    if status not in STATES or not 0<=hours<=24 or (status in ('ON_HOLD','COMPLETED') and not notes.strip()): raise ValueError('Valid status, hours and work notes/hold reason required.')
    if material.strip() and (quantity<=0 or unit_cost<0): raise ValueError('Enter valid material quantity and cost.')
    with connect() as c:
        a=require(c,actor); r=one(c,'SELECT * FROM service_request WHERE request_id=%s FOR UPDATE',(rid,))
        if not r or r['current_status'] in CLOSED: raise ValueError('Request is closed.')
        assignment=one(c,"SELECT * FROM assignment WHERE request_id=%s AND assignment_status IN ('ASSIGNED','IN_PROGRESS','ON_HOLD') ORDER BY assignment_id DESC LIMIT 1 FOR UPDATE",(rid,))
        if expected is not None and (r['description']!=expected['description'] or r['current_status']!=expected['status'] or (assignment['assignment_id'] if assignment else None)!=expected['assignment_id']): raise ValueError('Request changed. Refresh and try again.')
        if not assignment or (a['role']=='TECHNICIAN' and a['technician_id']!=assignment['technician_id']): raise ValueError('No current assignment for your account.')
        if description is not None:
            if a['role'] not in MANAGERS or not description.strip(): raise ValueError('Only managers may edit descriptions.')
            c.execute('UPDATE service_request SET description=%s WHERE request_id=%s',(description.strip(),rid))
        aid=assignment['assignment_id']
        c.execute("UPDATE assignment SET assignment_status=%s,started_at=CASE WHEN %s IN ('IN_PROGRESS','COMPLETED') THEN COALESCE(started_at,NOW()) ELSE started_at END,completed_at=CASE WHEN %s='COMPLETED' THEN NOW() ELSE NULL END,hold_reason=%s WHERE assignment_id=%s",(status,status,status,notes[:500] if status=='ON_HOLD' else None,aid))
        c.execute("UPDATE service_request SET current_status=%s,completed_at=CASE WHEN %s='COMPLETED' THEN NOW() ELSE NULL END WHERE request_id=%s",(status,status,rid))
        c.execute('INSERT INTO work_log(assignment_id,entered_by_user_id,notes,hours_worked,logged_at) VALUES (%s,%s,%s,%s,NOW())',(aid,a['user_id'],notes,hours))
        if material.strip(): c.execute('INSERT INTO material_used(assignment_id,item,unit_cost,quantity) VALUES (%s,%s,%s,%s)',(aid,material.strip(),unit_cost,quantity))
        if status!=r['current_status']: history(c,rid,r['current_status'],status,a['user_id'],notes)


def save_dashboard_row(actor,old,description,status,hours,notes,material='',quantity=1,unit_cost=0):
    """Restore original popup: description-only edits need no work entry."""
    if not isinstance(description,str) or not description.strip(): raise ValueError('Description is required.')
    work_changed=status!=old['status'] or bool(hours or notes.strip() or material.strip())
    if work_changed:
        if not old['assignment_id']: raise ValueError('Assign a technician before updating work.')
        return update_work(actor,old['id'],status,hours,notes,material,quantity,unit_cost,description if description!=old['description'] else None,expected=old)
    with connect() as c:
        a=require(c,actor); r=one(c,'SELECT * FROM service_request WHERE request_id=%s FOR UPDATE',(old['id'],))
        if not r or r['current_status'] in CLOSED: raise ValueError('Request is not editable.')
        assignment=one(c,"SELECT assignment_id,technician_id FROM assignment WHERE request_id=%s AND assignment_status IN ('ASSIGNED','IN_PROGRESS','ON_HOLD') ORDER BY assignment_id DESC LIMIT 1 FOR UPDATE",(old['id'],))
        if r['description']!=old['description'] or r['current_status']!=old['status'] or (assignment['assignment_id'] if assignment else None)!=old['assignment_id']: raise ValueError('Request changed. Refresh and try again.')
        if a['role'] not in MANAGERS and (not assignment or a['technician_id']!=assignment['technician_id']): raise ValueError('Work update not permitted.')
        if description!=r['description']:
            if a['role'] not in MANAGERS: raise ValueError('Only managers can edit descriptions.')
            c.execute('UPDATE service_request SET description=%s WHERE request_id=%s',(description.strip(),old['id']))

# User and technician management use the same app_user identity.
def save_user(actor,uid,first,last,email,role,department,active,pw,shop=None,availability='AVAILABLE',skills=None):
    first,last,email=first.strip(),last.strip(),email.strip().lower()
    if not first or not last or len(first+' '+last)>100 or not re.fullmatch(r'[^@\s]+@[^@\s]+\.[^@\s]+',email) or len(email)>150: raise ValueError('Enter valid name and email.')
    if role not in (*MANAGERS,'TECHNICIAN','REQUESTER'): raise ValueError('Invalid role.')
    with connect() as c:
        a=require(c,actor,True)
        if a['role']!='ADMINISTRATOR': raise ValueError('Administrator access required.')
        if uid:
            old=one(c,'SELECT role FROM app_user WHERE user_id=%s FOR UPDATE',(uid,))
            if not old or old['role']!=role: raise ValueError('Existing roles cannot be changed here.')
            if uid==a['user_id'] and not active: raise ValueError('Cannot deactivate your own account.')
            c.execute('UPDATE app_user SET first_name=%s,last_name=%s,name=%s,email=%s,department_id=%s,is_active=%s WHERE user_id=%s',(first,last,first+' '+last,email,department,int(active),uid))
            if pw: c.execute('UPDATE app_user SET password_hash=%s WHERE user_id=%s',(password_hash(pw),uid))
        else:
            c.execute('INSERT INTO app_user(department_id,name,email,password_hash,role,is_active,first_name,last_name) VALUES (%s,%s,%s,%s,%s,%s,%s,%s)',(department,first+' '+last,email,password_hash(pw),role,int(active),first,last)); uid=c.lastrowid
        if role=='TECHNICIAN':
            if not shop or not skills: raise ValueError('Select a shop and at least one skill.')
            t=one(c,'SELECT technician_id FROM technician WHERE user_id=%s',(uid,))
            if t:
                tid=t['technician_id']; c.execute('UPDATE technician SET shop_id=%s,availability_status=%s WHERE technician_id=%s',(shop,availability,tid))
            else:
                c.execute('INSERT INTO technician(user_id,shop_id,availability_status) VALUES (%s,%s,%s)',(uid,shop,availability)); tid=c.lastrowid
            current={x['category_id']:x['skill_level'] for x in _skills(c,tid)}
            c.execute('DELETE FROM technician_skill WHERE technician_id=%s',(tid,))
            for cat in skills: c.execute('INSERT INTO technician_skill(technician_id,category_id,skill_level) VALUES (%s,%s,%s)',(tid,cat,current.get(cat,'INTERMEDIATE')))

def _skills(c,tid):
    c.execute('SELECT category_id,skill_level FROM technician_skill WHERE technician_id=%s',(tid,)); return c.fetchall()

MASTER={ 'Building':('building','building_id',['name','building_code','campus_area']), 'Room / Location':('location','location_id',['building_id','room','outdoor_area']), 'Department':('department','department_id',['name']), 'Category':('service_category','category_id',['name','description']), 'Shop':('shop','shop_id',['name','shop_code','description']), 'Priority Rules':('priority_rule','priority_rule_id',['priority_name','minimum_score','maximum_score','target_response_hours','description']) }
def save_master(actor,kind,id,values):
    table,pk,cols=MASTER[kind]
    with connect() as c:
        a=require(c,actor,True)
        if a['role']!='ADMINISTRATOR': raise ValueError('Administrator access required.')
        if kind=='Priority Rules': raise ValueError('Priority rules are read-only in this version to preserve non-overlapping score bands.')
        if kind=='Room / Location' and not (values[1] or values[2]): raise ValueError('Enter room or outdoor area.')
        if kind!='Room / Location' and any(not str(v).strip() for v in values): raise ValueError('Complete all fields.')
        if id: c.execute(f'UPDATE `{table}` SET '+','.join(f'`{x}`=%s' for x in cols)+f' WHERE `{pk}`=%s',(*values,id))
        else: c.execute(f'INSERT INTO `{table}` ('+','.join(f'`{x}`' for x in cols)+') VALUES ('+','.join(['%s']*len(cols))+')',tuple(values))


def save_inline_requests(actor, updates):
    """Save original grid edits atomically against the existing normalized schema."""
    with connect() as c:
        require(c, actor, True)
        for old,new in sorted(updates,key=lambda pair: pair[0]['id']):
            rid=old['id']
            current=one(c,'SELECT * FROM service_request WHERE request_id=%s FOR UPDATE',(rid,))
            if not current or current['current_status'] in CLOSED:
                raise ValueError('Request is no longer editable.')
            for source,target in [('description','description'),('location_id','location_id'),('category_id','category_id'),('urgency_score','urgency'),('safety_risk_score','safety'),('impact_score','impact'),('current_status','status')]:
                if current[source]!=old[target]: raise ValueError('Request changed. Refresh and try again.')
            a=one(c,"SELECT assignment_id,technician_id FROM assignment WHERE request_id=%s AND assignment_status<>'REASSIGNED' ORDER BY assignment_id DESC LIMIT 1 FOR UPDATE",(rid,))
            if (a['assignment_id'] if a else None)!=old['assignment_id']: raise ValueError('Assignment changed. Refresh and try again.')
            building,room,category,desc=(new[k] for k in ('Location','Room','Category','Description'))
            if not all(isinstance(x,str) and x.strip() for x in (building,category,desc)): raise ValueError('Building, category and description are required.')
            if not isinstance(room,str): raise ValueError('Enter a valid existing room or outdoor area.')
            loc=old['location_id']
            if (building,room)!=(old['location'],old['room']):
                c.execute("SELECT l.location_id FROM location l JOIN building b ON b.building_id=l.building_id WHERE b.name=%s AND COALESCE(l.room,l.outdoor_area,'')=%s",(building,room)); matches=c.fetchall()
                if len(matches)!=1: raise ValueError('Building and room must identify exactly one existing location. Use Facilities Management to add a location first.')
                loc=matches[0]['location_id']
            cat=old['category_id']
            if category!=old['category']:
                if a: raise ValueError('Cannot change an assigned request category.')
                c.execute('SELECT category_id FROM service_category WHERE name=%s',(category,)); matches=c.fetchall()
                if len(matches)!=1: raise ValueError('Choose an unambiguous existing category.')
                cat=matches[0]['category_id']
            ratings=[new[k] for k in ('Urgency','Safety Risk','Impact')]
            if any(x not in (1,2,3,4,5) for x in ratings): raise ValueError('Ratings must be 1–5.')
            u,s,i=map(int,ratings); score,rule=priority(c,u,s,i)
            c.execute('UPDATE service_request SET location_id=%s,category_id=%s,description=%s,urgency_score=%s,safety_risk_score=%s,impact_score=%s,priority_score=%s,priority_rule_id=%s WHERE request_id=%s',(loc,cat,desc.strip(),u,s,i,score,rule,rid))
