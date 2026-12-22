import streamlit as st
import pandas as pd
import db
st.set_page_config(page_title='MaintainIQ',page_icon='🔧',layout='wide')
try: db.init()
except (ValueError,db.Error) as e: st.error(str(e)); st.stop()

def run(fn,*args,**kwargs):
    try: fn(*args,**kwargs); st.session_state.flash='Saved successfully.'; st.rerun()
    except (ValueError,db.Error) as e: st.error(str(e))
def table(rs):
    if rs: st.dataframe(pd.DataFrame(rs),hide_index=True,width='stretch')
    else: st.info('No records to display.')
def label(s): return s.replace('_',' ').title()
def select(label_,mapping,current=None,key=None):
    if not mapping: st.warning('No options for '+label_); return None
    ids=list(mapping); return st.selectbox(label_,ids,index=ids.index(current) if current in ids else 0,format_func=lambda i:str(mapping[i]),key=key)
def request_table(rs):
    return pd.DataFrame([{'Request ID':r['request_code'],'Location':r['location'],'Room':r['room'],'Category':r['category'],'Description':r['description'],'Urgency':r['urgency'],'Safety Risk':r['safety'],'Impact':r['impact'],'Priority':label(r['priority']),'Status':label(r['status']),'Assigned Technician':r['technician']} for r in rs])

def show_requests(rs):
    if rs: st.dataframe(request_table(rs),width='stretch',hide_index=True)
    else: st.info('No records to display.')

def edit_request_table(rs):
    if not rs: st.info('No editable requests.'); return
    original=request_table(rs)
    editable=['Location','Room','Category','Description','Urgency','Safety Risk','Impact']
    config={
        'Location':st.column_config.SelectboxColumn('Location',options=sorted(set([x['name'] for x in db.rows('SELECT name FROM building')]+original['Location'].tolist())),required=True),
        'Category':st.column_config.SelectboxColumn('Category',options=sorted(set([x['name'] for x in db.rows('SELECT name FROM service_category')]+original['Category'].tolist())),required=True),
        'Room':st.column_config.TextColumn('Room'),
        'Description':st.column_config.TextColumn('Description',required=True,width='large'),
        **{k:st.column_config.NumberColumn(k,min_value=1,max_value=5,step=1,required=True) for k in ['Urgency','Safety Risk','Impact']}
    }
    st.caption('Double-click a cell to edit. Priority is recalculated on save. Assigned categories cannot be changed. Choose an existing building and enter an existing room or outdoor area exactly. Ratings use the original CMU 1–5 scale. Use Technician Assignments or Dashboard to update assignment and work status.')
    import hashlib
    version=hashlib.sha256(original.to_json().encode()).hexdigest()[:16]
    with st.form('inline_request_form'):
        edited=st.data_editor(original,hide_index=True,width='stretch',num_rows='fixed',disabled=[c for c in original.columns if c not in editable],column_config=config,key='inline_'+version+'_'+str(st.session_state.get('inline_revision',0)))
        save=st.form_submit_button('Save Changes',type='primary')
        reset=st.form_submit_button('Discard Changes')
    if reset:
        st.session_state.inline_revision=st.session_state.get('inline_revision',0)+1; st.rerun()
    if save:
        updates=[]
        for r,(_,old),(_,new) in zip(rs,original.iterrows(),edited.iterrows()):
            if any(old[k]!=new[k] for k in editable):
                updates.append((r,{k:new[k] for k in editable}))
        if not updates: st.info('No changes to save.')
        else:
            try:
                db.save_inline_requests(actor,updates)
                st.session_state.inline_revision=st.session_state.get('inline_revision',0)+1
                st.session_state.flash='Request changes saved.'; st.rerun()
            except (ValueError,db.Error) as e: st.error(str(e))

def pick_request(rs,key):
    mapping={r['id']:r for r in rs}; rid=select('Select Request',{r['id']:r['request_code']+' — '+r['description'] for r in rs},key=key); return mapping.get(rid)

actor=db.account(st.session_state.get('uid')) if st.session_state.get('uid') else None
if not actor or actor['role'] not in (*db.MANAGERS,'TECHNICIAN') or (actor['role']=='TECHNICIAN' and not actor['technician_id']):
    st.title('🔧 MaintainIQ'); st.subheader('Smart Maintenance Operations & Technician Assignment System')
    with st.form('login',clear_on_submit=True):
        email=st.text_input('Email address'); pw=st.text_input('Password',type='password'); submit=st.form_submit_button('Sign In')
    if submit:
        result=db.authenticate(email,pw)
        if result: st.session_state.uid=result['user_id']; st.rerun()
        else: st.error('Invalid email or password. Ask the project administrator to configure a demo account.')
    st.stop()
manager=actor['role'] in db.MANAGERS; admin=actor['role']=='ADMINISTRATOR'
st.sidebar.title('MaintainIQ Menu'); st.sidebar.caption('Database: '+db.DATABASE); st.sidebar.caption(actor['name']); st.sidebar.caption('Facilities Manager' if manager else 'Technician')
if st.sidebar.button('Logout'): st.session_state.clear(); st.rerun()
menu=['Dashboard']+(['Create Request','Request History','Technicians','Technician Assignments','Reports & History'] if manager else ['My Assigned Work','Work History'])+(['User Management','Facilities Management'] if admin else [])
page=st.sidebar.radio('Select Page',menu,key='navigation')
st.title('🔧 MaintainIQ'); st.caption('Smart Maintenance Operations & Technician Assignment System | Prototype for CMU Facilities Management')
if st.session_state.get('flash'): st.success(st.session_state.pop('flash'))
records=db.requests(actor)

def request_form(r=None):
    r=r or {}; suffix=str(r.get('id','new'))
    buildings=db.rows('SELECT building_id,name FROM building ORDER BY name'); locs=db.rows('SELECT location_id,building_id,room,outdoor_area FROM location ORDER BY room,location_id'); existing=next((x for x in locs if x['location_id']==r.get('location_id')), {})
    bid=select('Building',{x['building_id']:x['name'] for x in buildings},existing.get('building_id'),key='building'+suffix)
    locations={x['location_id']:' / '.join(y for y in (x['room'],x['outdoor_area']) if y) or 'Building-wide' for x in locs if x['building_id']==bid}
    cats={x['category_id']:x['name'] for x in db.rows('SELECT category_id,name FROM service_category ORDER BY name')}
    users={x['user_id']:x['name']+' — '+x['email'] for x in db.rows('SELECT user_id,name,email FROM app_user WHERE is_active=1 ORDER BY name')}
    with st.form('request'+suffix):
        if r:
            loc=select('Room / Location',locations,r.get('location_id'))
        else:
            location_type=st.radio('Location Type',['Room / Indoor','Outdoor Area'],horizontal=True)
            location_text=st.text_input('Room / Location',placeholder='Enter room number or location',max_chars=100)
            loc=(bid,location_type,location_text)
        cat=select('Maintenance Category',cats,r.get('category_id'))
        who=select('Requested for',users,r.get('requested_for_user_id',actor['user_id'])) if not r else r['requested_for_user_id']
        channels=['WEB','PHONE','EMAIL','SSRID','OTHER']; channel=st.selectbox('Source channel',channels) if not r else r['source_channel']
        desc=st.text_area('Problem Description',r.get('description','')); notes=st.text_area('Access notes',r.get('access_notes') or '')
        levels={1:'Low (1)',2:'Below medium (2)',3:'Medium (3)',4:'Above medium (4)',5:'High (5)'}
        u=st.selectbox('Urgency Level',list(levels),index=int(r.get('urgency',3))-1,format_func=levels.get)
        s=st.selectbox('Safety Risk',list(levels),index=int(r.get('safety',1))-1,format_func=levels.get)
        i=st.selectbox('Impact Level',list(levels),index=int(r.get('impact',3))-1,format_func=levels.get)
        submit=st.form_submit_button('Save Changes' if r else 'Analyze & Save Maintenance Request')
    if submit:
        if None in (loc,cat,who) or (not r and (bid is None or not location_text.strip())): st.error('Select a building, category and requester, and enter a location.')
        else: run(db.save_request,actor,loc,cat,desc,u,s,i,who,channel,notes,r.get('id'))

def work_form(r,allow_desc=False):
    st.write('Assigned technician:',r['technician'])
    with st.form('work'+str(r['id'])):
        desc=st.text_area('Problem Description',r['description']) if allow_desc and manager else None
        status=st.selectbox('Work Status',db.STATES,index=db.STATES.index(r['status']) if r['status'] in db.STATES else 0,format_func=label)
        hours=st.number_input('Additional hours worked',0.0,24.0,step=.5); notes=st.text_area('Work notes / hold reason'); material=st.text_input('Material used (optional)',max_chars=150); quantity=st.number_input('Quantity',.01,99999.0,1.0); cost=st.number_input('Unit cost ($)',0.0,999999.0,0.0); submit=st.form_submit_button('Save Work Update')
    if submit: run(db.update_work,actor,r['id'],status,hours,notes,material,quantity,cost,desc)

@st.dialog('Edit Maintenance Request')
def edit_popup(r):
    st.write(f"**{r['request_code']} — {r['location']}**")
    st.caption('Assigned technician: '+r['technician'])
    assigned=bool(r['assignment_id'])
    with st.form('popup_'+str(r['id'])):
        desc=st.text_area('Problem Description',r['description'],disabled=not manager)
        states=list(db.STATES) if assigned else [r['status']]
        if r['status'] not in states: states.insert(0,r['status'])
        status=st.selectbox('Work Status',states,index=states.index(r['status']),format_func=label,disabled=not assigned)
        hours=st.number_input('Additional hours worked',0.0,24.0,step=.5,disabled=not assigned)
        notes=st.text_area('Work notes / hold reason',disabled=not assigned)
        material=st.text_area('Materials used (optional)',max_chars=150,disabled=not assigned)
        quantity=st.number_input('Quantity',.01,99999.0,1.0,disabled=not assigned)
        cost=st.number_input('Unit cost ($)',0.0,999999.0,0.0,disabled=not assigned)
        save=st.form_submit_button('Save Changes',type='primary')
    if save:
        run(db.save_dashboard_row,actor,r,desc,status,hours,notes,material,quantity,cost)
    if st.button('Cancel',key='cancel_popup_'+str(r['id'])): st.rerun()

def history(r):
    st.subheader('Status History'); table(db.rows('SELECT h.old_status,h.new_status,u.name AS actor,h.changed_at,h.reason FROM status_history h JOIN app_user u ON u.user_id=h.changed_by_user_id WHERE h.request_id=%s ORDER BY h.history_id DESC',(r['id'],)))
    st.subheader('Work History'); table(db.rows('SELECT a.assignment_id,u.name AS actor,w.hours_worked,w.notes,w.logged_at FROM work_log w JOIN assignment a ON a.assignment_id=w.assignment_id JOIN app_user u ON u.user_id=w.entered_by_user_id WHERE a.request_id=%s ORDER BY w.worklog_id DESC',(r['id'],)))
    st.subheader('Materials'); table(db.rows('SELECT m.item,m.quantity,m.unit_cost FROM material_used m JOIN assignment a ON a.assignment_id=m.assignment_id WHERE a.request_id=%s',(r['id'],)))

if page=='Dashboard':
    st.header('Maintenance Dashboard'); cols=st.columns(5)
    metrics=[('Total Requests',len(records)),('New Requests',sum(r['status']=='NEW' for r in records)),('In Progress',sum(r['status']=='IN_PROGRESS' for r in records)),('Completed',sum(r['status']=='COMPLETED' for r in records)),('Available Technicians',sum(t['availability_status']=='AVAILABLE' and t['is_active'] for t in db.techs())) if manager else ('On Hold',sum(r['status']=='ON_HOLD' for r in records))]
    for c,(name,n) in zip(cols,metrics): c.metric(name,n)
    st.subheader('Current Maintenance Requests' if manager else 'My Maintenance Work')
    st.caption('Click Edit to open a small work update window. Completed and cancelled requests are read-only.' + (' Click a technician name or Assign to open the assignment page.' if manager else ''))
    widths=[.7,1.3,1,2,.9,1.1,1.25,.7]
    for c,h in zip(st.columns(widths),['ID','Location','Category','Description','Priority','Status','Assigned Technician','Action']): c.markdown('**'+h+'**')
    def goto(rid): st.session_state.navigation='Technician Assignments'; st.session_state.assignment_pick=rid
    if not records: st.info('No maintenance requests.')
    for r in sorted(records,key=lambda r:(r['status'] in db.CLOSED,r['id'])):
        rid=r['id']; closed=r['status'] in db.CLOSED; assigned=bool(r['assignment_id'])
        cols=st.columns(widths)
        for c,v in zip(cols,[r['request_code'],r['location']+((' / '+r['room']) if r['room'] else ''),r['category'],r['description'],label(r['priority']),label(r['status'])]): c.write(v)
        if manager and not closed: cols[6].button(r['technician'] if assigned else 'Assign',key='goto'+str(rid),on_click=goto,args=(rid,),width='stretch')
        else: cols[6].write(r['technician'])
        if cols[7].button('Edit',key='edit_popup_'+str(rid),disabled=closed): edit_popup(r)
elif page=='Create Request': st.header('Create Maintenance Request'); request_form()
elif page in ('Request History','Work History'):
    st.header(page); search=st.text_input('Search by ID, building or problem'); statuses=['All']+sorted({r['status'] for r in records}); status=st.selectbox('Filter by Status',statuses,format_func=label)
    rs=[r for r in records if (page!='Work History' or r['status'] in db.CLOSED) and (status=='All' or status==r['status']) and search.lower() in (r['request_code']+' '+r['location']+' '+r['description']).lower()]
    if manager:
        edit_request_table([r for r in rs if r['status'] not in db.CLOSED])
        closed=[r for r in rs if r['status'] in db.CLOSED]
        if closed:
            st.subheader('Completed / cancelled requests (read-only)'); show_requests(closed)
    else: show_requests(rs)
    st.caption('Select a request below only to view its history.')
    r=pick_request(rs,'history_pick')
    if r: history(r)
elif page=='My Assigned Work':
    st.header(page); rs=[r for r in records if r['status'] not in db.CLOSED]; show_requests(rs); r=pick_request(rs,'work_pick')
    if r: work_form(r)
elif page=='Technician Assignments':
    st.header(page)
    rs=[r for r in records if r['status'] not in db.CLOSED]
    if st.session_state.get('assignment_pick') not in {r['id'] for r in rs}:
        st.session_state.pop('assignment_pick',None)
    r=pick_request(rs,'assignment_pick')
    if r:
        show_requests([r])
        assigned=bool(r['assignment_id'])
        if assigned:
            st.success('Currently Assigned Technician: '+r['technician'])
            st.write('Current Status:',label(r['status']))
            reassign=st.checkbox('Reassign Technician',key='reassign_'+str(r['id']))
        else:
            st.info('No technician assigned yet.')
            reassign=True
        if reassign:
            eligible = [
    t for t in db.recommend(r['category_id'])
    if t['id'] != r['technician_id']
]
            if eligible:
                table([{'Technician':t['name'],'Active Requests':t['workload']} for t in eligible])
                st.caption('Qualified and available technicians ranked by active workload.')
                st.info('Recommended Technician: '+eligible[0]['name'])
                tid=select('Select New Technician' if assigned else 'Assign Technician',{t['id']:t['name'] for t in eligible},key='assign_tech_'+str(r['id']))
                if st.button('Confirm Reassignment' if assigned else 'Confirm Assignment',disabled=tid==r['technician_id']):
                    run(db.assign,actor,r['id'],tid)
            else:
                st.warning('No available qualified technician.')
        if assigned:
            with st.expander('Work hours, notes and materials'):
                work_form(r)
elif page in ('Technicians','User Management'):
    st.header(page)
    techs=db.techs(); by_user={t['user_id']:t for t in techs}
    if page=='Technicians': table([{k:v for k,v in t.items() if k!='user_id'} for t in techs])
    users=db.rows('SELECT user_id,first_name,last_name,name,email,role,department_id,is_active FROM app_user WHERE is_active=1 ORDER BY name')
    if page=='User Management': table(users)
    if admin:
        pool=[u for u in users if page!='Technicians' or u['role']=='TECHNICIAN']; uid=select('Add or Edit',{None:'Add new account',**{u['user_id']:u['name']+' — '+u['email'] for u in pool}},key='edit_user'); u=next((x for x in pool if x['user_id']==uid),{}); t=by_user.get(uid,{})
        role=u.get('role') or ('TECHNICIAN' if page=='Technicians' else st.selectbox('Role',(*db.MANAGERS,'TECHNICIAN','REQUESTER')))
        depts={None:'None',**{x['department_id']:x['name'] for x in db.rows('SELECT department_id,name FROM department ORDER BY name')}}
        shops={x['shop_id']:x['name'] for x in db.rows('SELECT shop_id,name FROM shop ORDER BY name')}; skills={x['category_id']:x['name'] for x in db.rows('SELECT category_id,name FROM service_category ORDER BY name')}
        oldskills=[x['category_id'] for x in db.rows('SELECT category_id FROM technician_skill WHERE technician_id=%s',(t['id'],))] if t else []
        with st.form('account'+str(uid)):
            st.write('Role:',label(role)); first=st.text_input('First Name',u.get('first_name') or ''); last=st.text_input('Last Name',u.get('last_name') or ''); email=st.text_input('Email',u.get('email','')); dep=select('Department',depts,u.get('department_id')); active=st.checkbox('Active',bool(u.get('is_active',1))); pw=st.text_input('New password (blank keeps existing)' if uid else 'Initial password',type='password')
            shop=None; avail='AVAILABLE'; selected=[]
            if role=='TECHNICIAN':
                shop=select('Shop',shops,t.get('shop_id')); av=['AVAILABLE','BUSY','UNAVAILABLE']; avail=st.selectbox('Availability',av,index=av.index(t.get('availability_status','AVAILABLE')),format_func=label); selected=st.multiselect('Technical Skills',list(skills),default=oldskills,format_func=skills.get)
            submit=st.form_submit_button('Save User / Technician')
        if submit: run(db.save_user,actor,uid,first,last,email,role,dep,active,pw,shop,avail,selected)
elif page=='Facilities Management':
    st.header(page); kind=st.radio('Manage',list(db.MASTER),horizontal=True); tbl,pk,fields=db.MASTER[kind]; rs=db.rows(f'SELECT * FROM `{tbl}` ORDER BY `{pk}`'); table(rs)
    if kind=='Priority Rules': st.caption('Original priority score bands retained; read-only here.')
    else:
        rid=select('Add or Edit',{None:'Add new record',**{r[pk]:str(r.get('name') or r.get('room') or r.get('outdoor_area') or r[pk])+' (#'+str(r[pk])+')' for r in rs}},key='master'+kind); r=next((x for x in rs if x[pk]==rid),{})
        with st.form('masterform'+kind+str(rid)):
            vals=[]
            for f in fields:
                if f=='building_id': vals.append(select('Building',{b['building_id']:b['name'] for b in db.rows('SELECT building_id,name FROM building ORDER BY name')},r.get(f)))
                else: vals.append(st.text_input(label(f),str(r.get(f) or '')))
            submit=st.form_submit_button('Save Facility')
        if submit: run(db.save_master,actor,kind,rid,vals)
elif page=='Reports & History':
    st.header(page); show_requests(records); r=pick_request(records,'report_pick')
    if r:
        history(r); st.subheader('Recommendation History'); table(db.rows('SELECT tr.rank_position,u.name,tr.recommendation_score,tr.recommendation_reason,tr.generated_at FROM technician_recommendation tr JOIN technician t ON t.technician_id=tr.technician_id JOIN app_user u ON u.user_id=t.user_id WHERE tr.request_id=%s ORDER BY tr.recommendation_id DESC',(r['id'],)))
        st.subheader('Job Cost (recorded estimates)'); table(db.rows('SELECT labor_cost,material_cost,contractor_fee,total_cost FROM job_cost WHERE request_id=%s',(r['id'],))); st.subheader('Feedback'); table(db.rows('SELECT rating,comment,created_at FROM feedback WHERE request_id=%s',(r['id'],)))
