import sqlite3
import hashlib
import hmac
import time
from pathlib import Path
from datetime import date, datetime
import pandas as pd
import streamlit as st

DB_FILE = Path(__file__).with_name('royal_stay.db')
HOTEL_NAME = 'Royal Stay Hotel & Resort'
NAVY, BLUE, GOLD = '#142B4A', '#244E78', '#D6AE55'

st.set_page_config(page_title=HOTEL_NAME, page_icon='🏨', layout='wide')
st.markdown(f'''<style>
@import url('https://fonts.googleapis.com/css2?family=DM+Sans:wght@400;500;600;700&family=Playfair+Display:wght@600;700&display=swap');
:root {{ --navy:{NAVY}; --blue:{BLUE}; --gold:{GOLD}; }}
.stApp {{background:linear-gradient(135deg,#f4f6fa 0%,#edf1f7 100%);color:#1d2939;font-family:'DM Sans',sans-serif}}
[data-testid="stHeader"] {{background:rgba(244,246,250,.85)}}
.block-container {{padding-top:2rem;padding-bottom:2rem;max-width:1440px}}
section[data-testid="stSidebar"] {{background:linear-gradient(180deg,#101f35 0%,#1c3b5e 100%);border-right:1px solid #29496c}}
section[data-testid="stSidebar"] * {{color:#edf3fa!important}}
section[data-testid="stSidebar"] [data-testid="stRadio"] label {{padding:8px 10px;border-radius:9px}}
[data-testid="stMetric"] {{background:#fff;border:1px solid #e7ebf1;padding:18px 20px;border-radius:16px;box-shadow:0 5px 18px rgba(16,31,53,.045)}}
[data-testid="stMetricLabel"] {{color:#667085;font-weight:600}}
[data-testid="stMetricValue"] {{color:{NAVY};font-weight:700}}
.stButton>button,.stFormSubmitButton>button {{background:linear-gradient(100deg,{NAVY},{BLUE});color:#fff;border:0;border-radius:10px;padding:.62rem 1.1rem;font-weight:600;box-shadow:0 4px 10px rgba(20,43,74,.12);transition:.2s}}
.stButton>button:hover,.stFormSubmitButton>button:hover {{background:{BLUE};color:white;transform:translateY(-1px)}}
[data-testid="stDataFrame"] {{border:1px solid #e7ebf1;border-radius:12px;overflow:hidden}}
[data-testid="stExpander"] {{background:#fff;border:1px solid #e7ebf1;border-radius:12px}}
input,textarea,[data-baseweb="select"]>div {{border-radius:9px!important}}
.brand {{background:linear-gradient(110deg,#10223a 0%,#244e78 72%,#315e83 100%);padding:25px 30px;border-radius:18px;color:white;margin:0 0 24px;box-shadow:0 12px 30px rgba(16,34,58,.13);position:relative;overflow:hidden}}
.brand:after {{content:'✦';position:absolute;right:34px;top:-24px;font-size:120px;color:rgba(214,174,85,.18)}}
.brand h1 {{font-family:'Playfair Display',serif;color:{GOLD};margin:0;font-size:32px;letter-spacing:.4px}}
.brand p {{margin:5px 0 0;color:#e5edf6;font-size:13px;letter-spacing:1.4px;text-transform:uppercase}}
.login-card {{background:white;padding:28px;border:1px solid #e6ebf2;border-radius:18px;box-shadow:0 18px 50px rgba(16,31,53,.09)}}
h1,h2,h3 {{color:{NAVY}}}
footer {{visibility:hidden}}
</style>''', unsafe_allow_html=True)


def connect():
    con = sqlite3.connect(DB_FILE, check_same_thread=False)
    con.row_factory = sqlite3.Row
    con.execute('PRAGMA foreign_keys=ON')
    return con


def password_hash(password, salt=None):
    salt = salt or __import__('secrets').token_hex(16)
    digest = hashlib.pbkdf2_hmac('sha256', password.encode(), salt.encode(), 240000).hex()
    return f"pbkdf2${salt}${digest}"


def verify_password(password, stored):
    if stored.startswith('pbkdf2$'):
        _, salt, expected = stored.split('$', 2)
        actual = hashlib.pbkdf2_hmac('sha256', password.encode(), salt.encode(), 240000).hex()
        return hmac.compare_digest(actual, expected)
    # Upgrade old demo databases that stored a plain-text password.
    return hmac.compare_digest(password, stored)

def init_db():
    with connect() as con:
        con.executescript('''
        CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY, username TEXT UNIQUE, password TEXT, role TEXT DEFAULT 'Admin');
        CREATE TABLE IF NOT EXISTS rooms(id INTEGER PRIMARY KEY, number TEXT UNIQUE, room_type TEXT, rate REAL NOT NULL, status TEXT DEFAULT 'Available');
        CREATE TABLE IF NOT EXISTS customers(id INTEGER PRIMARY KEY, name TEXT NOT NULL, phone TEXT NOT NULL, email TEXT DEFAULT '', address TEXT DEFAULT '');
        CREATE TABLE IF NOT EXISTS bookings(id INTEGER PRIMARY KEY, customer_id INTEGER NOT NULL, room_id INTEGER NOT NULL, check_in TEXT NOT NULL, check_out TEXT NOT NULL, status TEXT DEFAULT 'Booked', created_at TEXT DEFAULT CURRENT_TIMESTAMP, FOREIGN KEY(customer_id) REFERENCES customers(id), FOREIGN KEY(room_id) REFERENCES rooms(id));
        CREATE TABLE IF NOT EXISTS menu_items(id INTEGER PRIMARY KEY, name TEXT UNIQUE, price REAL NOT NULL, available INTEGER DEFAULT 1);
        CREATE TABLE IF NOT EXISTS food_orders(id INTEGER PRIMARY KEY, booking_id INTEGER NOT NULL, item_id INTEGER NOT NULL, quantity INTEGER NOT NULL, line_total REAL NOT NULL, created_at TEXT DEFAULT CURRENT_TIMESTAMP, FOREIGN KEY(booking_id) REFERENCES bookings(id), FOREIGN KEY(item_id) REFERENCES menu_items(id));
        CREATE TABLE IF NOT EXISTS bills(id INTEGER PRIMARY KEY, booking_id INTEGER NOT NULL UNIQUE, room_total REAL, food_total REAL, tax_rate REAL, tax REAL, discount REAL DEFAULT 0, total REAL, created_at TEXT DEFAULT CURRENT_TIMESTAMP, FOREIGN KEY(booking_id) REFERENCES bookings(id));
        CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT);
        ''')
        con.execute("INSERT OR IGNORE INTO users(username,password,role) VALUES('admin',?,'Admin')", (password_hash('admin123'),))
        # Upgrade legacy plain-text passwords to salted PBKDF2 hashes.
        for user in con.execute('SELECT id,password FROM users').fetchall():
            if not user['password'].startswith('pbkdf2$'):
                con.execute('UPDATE users SET password=? WHERE id=?', (password_hash(user['password']), user['id']))
        for i in range(1, 51):
            typ = 'Deluxe' if i <= 20 else ('Suite' if i <= 30 else 'Standard')
            rate = 2500 if typ == 'Deluxe' else (4000 if typ == 'Suite' else 1500)
            con.execute("INSERT OR IGNORE INTO rooms(number,room_type,rate,status) VALUES(?,?,?,'Available')", (f'{i:03}', typ, rate))
        for name, price in [('Veg Thali',150),('Paneer Butter Masala',250),('Veg Biryani',200),('Coffee',50),('Cold Drink',40)]:
            con.execute('INSERT OR IGNORE INTO menu_items(name,price) VALUES(?,?)',(name,price))
        con.execute("INSERT OR IGNORE INTO settings(key,value) VALUES('tax_rate','5')")
        con.execute("INSERT OR IGNORE INTO settings(key,value) VALUES('hotel_name',?)",(HOTEL_NAME,))


def query(sql, params=()):
    with connect() as con:
        return pd.read_sql_query(sql, con, params=params)


def execute(sql, params=()):
    with connect() as con:
        cur = con.execute(sql, params)
        return cur.lastrowid


def setting(key, default=''):
    df = query('SELECT value FROM settings WHERE key=?',(key,))
    return df.iloc[0,0] if not df.empty else default


def money(value): return f'₹{float(value or 0):,.2f}'

init_db()
if 'logged_in' not in st.session_state: st.session_state.logged_in = False
if 'login_attempts' not in st.session_state: st.session_state.login_attempts = 0
if 'lock_until' not in st.session_state: st.session_state.lock_until = 0

if not st.session_state.logged_in:
    _, center, _ = st.columns([1,1.05,1])
    with center:
        st.markdown(f'<div class="brand" style="text-align:center;margin-top:55px"><h1>ROYAL STAY</h1><p>Hotel & Resort · Management Suite</p></div>',unsafe_allow_html=True)
        st.markdown('<div class="login-card">', unsafe_allow_html=True)
        st.markdown('### Welcome back')
        st.caption('Sign in with your staff credentials to continue.')
        locked = time.time() < st.session_state.lock_until
        if locked:
            remaining = int(st.session_state.lock_until-time.time())
            st.error(f'Too many failed attempts. Try again in {remaining} seconds.')
        with st.form('login'):
            username = st.text_input('Username', placeholder='Enter your username')
            password = st.text_input('Password', type='password', placeholder='Enter your password')
            submitted = st.form_submit_button('SECURE SIGN IN', use_container_width=True, disabled=locked)
            if submitted:
                users = query('SELECT * FROM users WHERE username=?',(username.strip(),))
                if not users.empty and verify_password(password, str(users.iloc[0]['password'])):
                    st.session_state.logged_in = True
                    st.session_state.username = username.strip()
                    st.session_state.login_attempts = 0
                    st.rerun()
                else:
                    st.session_state.login_attempts += 1
                    if st.session_state.login_attempts >= 5:
                        st.session_state.lock_until = time.time() + 60
                        st.session_state.login_attempts = 0
                        st.error('Login temporarily locked for 60 seconds.')
                    else:
                        st.error(f'Invalid username or password. {5-st.session_state.login_attempts} attempts remaining.')
        st.markdown('</div>', unsafe_allow_html=True)
        st.caption('Demo access: **admin** / **admin123** · Change this password before real use.')
    st.stop()

with st.sidebar:
    st.markdown(f'<h2 style="color:{GOLD}!important">ROYAL STAY</h2><small>HOTEL MANAGEMENT</small>',unsafe_allow_html=True)
    page = st.radio('NAVIGATION',['Dashboard','Bookings','Customers','Rooms','Restaurant','Billing','Reports','Settings'],label_visibility='collapsed')
    st.divider()
    st.caption(f"Signed in: {st.session_state.username}")
    if st.button('Logout',use_container_width=True):
        st.session_state.logged_in=False
        st.session_state.pop('username', None)
        st.rerun()

st.markdown(f'<div class="brand"><h1>{setting("hotel_name", HOTEL_NAME)}</h1><p>Hotel Management System · Operations Console</p></div>',unsafe_allow_html=True)

if page == 'Dashboard':
    st.title('Dashboard')
    rooms = query('SELECT * FROM rooms')
    bookings = query('SELECT * FROM bookings')
    customers = query('SELECT * FROM customers')
    bills = query('SELECT * FROM bills')
    c1,c2,c3,c4 = st.columns(4)
    c1.metric('Total Rooms',len(rooms)); c2.metric('Available Rooms',int((rooms.status=='Available').sum()))
    c3.metric('Total Customers',len(customers)); c4.metric('Active Bookings',int(bookings.status.isin(['Booked','Checked In']).sum()) if not bookings.empty else 0)
    st.subheader('Recent Bookings')
    st.dataframe(query('''SELECT b.id AS Booking, c.name AS Customer, r.number AS Room, r.room_type AS Type, b.check_in AS Check_In, b.check_out AS Check_Out, b.status AS Status FROM bookings b JOIN customers c ON c.id=b.customer_id JOIN rooms r ON r.id=b.room_id ORDER BY b.id DESC LIMIT 10'''),use_container_width=True,hide_index=True)
    total = bills.total.sum() if not bills.empty else 0
    st.metric('Total Billed Revenue',money(total))

elif page == 'Customers':
    st.title('Customer Management')
    with st.expander('＋ Register New Customer',expanded=True):
        with st.form('customer_form',clear_on_submit=True):
            a,b = st.columns(2); name=a.text_input('Full name*'); phone=b.text_input('Phone number*')
            email=st.text_input('Email'); address=st.text_area('Address')
            if st.form_submit_button('Save Customer'):
                if name.strip() and phone.strip():
                    execute('INSERT INTO customers(name,phone,email,address) VALUES(?,?,?,?)',(name.strip(),phone.strip(),email.strip(),address.strip())); st.success('Customer saved.'); st.rerun()
                else: st.error('Name and phone are required.')
    st.subheader('Customer Directory')
    st.dataframe(query('SELECT id AS ID,name AS Name,phone AS Phone,email AS Email,address AS Address FROM customers ORDER BY id DESC'),use_container_width=True,hide_index=True)

elif page == 'Rooms':
    st.title('Room Management')
    rooms=query('SELECT id,number,room_type,rate,status FROM rooms ORDER BY number')
    a,b,c=st.columns(3); a.metric('Total Rooms',len(rooms)); b.metric('Available',int((rooms.status=='Available').sum())); c.metric('Occupied',int((rooms.status=='Occupied').sum()))
    st.dataframe(rooms.rename(columns={'id':'ID','number':'Room','room_type':'Category','rate':'Rate / night','status':'Status'}),use_container_width=True,hide_index=True)
    with st.expander('Add a room'):
        with st.form('room_form'):
            number=st.text_input('Room number'); typ=st.selectbox('Room type',['Standard','Deluxe','Suite']); rate=st.number_input('Rate per night (₹)',min_value=0.0,value=1500.0)
            if st.form_submit_button('Add Room'):
                try: execute('INSERT INTO rooms(number,room_type,rate,status) VALUES(?,?,?,?)',(number,typ,rate,'Available')); st.success('Room added.'); st.rerun()
                except sqlite3.IntegrityError: st.error('That room number already exists.')

elif page == 'Bookings':
    st.title('Room Booking')
    customers=query('SELECT id,name,phone FROM customers ORDER BY name')
    available=query("SELECT id,number,room_type,rate FROM rooms WHERE status='Available' ORDER BY number")
    with st.form('booking_form'):
        if customers.empty: st.info('Register a customer first in Customer Management.')
        if available.empty: st.warning('No rooms are currently available.')
        c1,c2=st.columns(2)
        cust=c1.selectbox('Customer',customers.id.tolist(),format_func=lambda x: f"{customers.loc[customers.id==x,'name'].iloc[0]} · {customers.loc[customers.id==x,'phone'].iloc[0]}") if not customers.empty else None
        room=c2.selectbox('Available room',available.id.tolist(),format_func=lambda x: f"Room {available.loc[available.id==x,'number'].iloc[0]} · {available.loc[available.id==x,'room_type'].iloc[0]} · {money(available.loc[available.id==x,'rate'].iloc[0])}/night") if not available.empty else None
        c3,c4=st.columns(2); ci=c3.date_input('Check-in',value=date.today()); co=c4.date_input('Check-out',value=date.today().replace(day=min(date.today().day+1,28)))
        if st.form_submit_button('Create Booking',disabled=customers.empty or available.empty):
            if co<=ci: st.error('Check-out must be after check-in.')
            else:
                execute('INSERT INTO bookings(customer_id,room_id,check_in,check_out,status) VALUES(?,?,?,?,?)',(cust,room,ci.isoformat(),co.isoformat(),'Booked'))
                execute("UPDATE rooms SET status='Occupied' WHERE id=?",(room,)); st.success('Booking created.'); st.rerun()
    st.subheader('All Bookings')
    data=query('''SELECT b.id AS Booking,c.name AS Customer,c.phone AS Phone,r.number AS Room,r.room_type AS Type,b.check_in AS Check_In,b.check_out AS Check_Out,b.status AS Status FROM bookings b JOIN customers c ON c.id=b.customer_id JOIN rooms r ON r.id=b.room_id ORDER BY b.id DESC''')
    st.dataframe(data,use_container_width=True,hide_index=True)
    if not data.empty:
        chosen=st.selectbox('Select booking to update',data.Booking.tolist())
        status=st.selectbox('Set booking status',['Booked','Checked In','Checked Out','Cancelled'])
        if st.button('Update Booking Status'):
            execute('UPDATE bookings SET status=? WHERE id=?',(status,int(chosen)))
            if status in ['Checked Out','Cancelled']:
                rid=query('SELECT room_id FROM bookings WHERE id=?',(int(chosen),)).iloc[0,0]
                execute("UPDATE rooms SET status='Available' WHERE id=?",(int(rid),))
            elif status in ['Booked','Checked In']:
                rid=query('SELECT room_id FROM bookings WHERE id=?',(int(chosen),)).iloc[0,0]
                execute("UPDATE rooms SET status='Occupied' WHERE id=?",(int(rid),))
            st.success('Booking updated.'); st.rerun()

elif page == 'Restaurant':
    st.title('Restaurant & Food Orders')
    items=query('SELECT id,name,price FROM menu_items WHERE available=1 ORDER BY name')
    with st.expander('Menu management'):
        with st.form('menu_add'):
            n=st.text_input('Item name'); p=st.number_input('Price (₹)',min_value=0.0,value=100.0)
            if st.form_submit_button('Add Menu Item'):
                try: execute('INSERT INTO menu_items(name,price) VALUES(?,?)',(n,p)); st.success('Item added.'); st.rerun()
                except sqlite3.IntegrityError: st.error('Menu item already exists.')
    st.dataframe(items.rename(columns={'id':'ID','name':'Item','price':'Price (₹)'}),use_container_width=True,hide_index=True)
    bookings=query("SELECT id FROM bookings WHERE status IN ('Booked','Checked In') ORDER BY id DESC")
    with st.form('food_order'):
        bid=st.selectbox('Booking ID',bookings.id.tolist()) if not bookings.empty else None
        iid=st.selectbox('Food item',items.id.tolist(),format_func=lambda x:f"{items.loc[items.id==x,'name'].iloc[0]} · {money(items.loc[items.id==x,'price'].iloc[0])}") if not items.empty else None
        qty=st.number_input('Quantity',min_value=1,value=1,step=1)
        if st.form_submit_button('Add Food Order',disabled=bookings.empty or items.empty):
            price=float(items.loc[items.id==iid,'price'].iloc[0]); execute('INSERT INTO food_orders(booking_id,item_id,quantity,line_total) VALUES(?,?,?,?)',(bid,iid,int(qty),price*qty)); st.success('Food order added.'); st.rerun()
    st.subheader('Recent Food Orders')
    st.dataframe(query('''SELECT f.id AS Order_ID,f.booking_id AS Booking,m.name AS Item,f.quantity AS Quantity,f.line_total AS Total,f.created_at AS Date FROM food_orders f JOIN menu_items m ON m.id=f.item_id ORDER BY f.id DESC'''),use_container_width=True,hide_index=True)

elif page == 'Billing':
    st.title('Billing & Payments')
    bookings=query("SELECT b.id,b.check_in,b.check_out,c.name,r.number,r.rate FROM bookings b JOIN customers c ON c.id=b.customer_id JOIN rooms r ON r.id=b.room_id WHERE b.status IN ('Booked','Checked In','Checked Out') ORDER BY b.id DESC")
    if bookings.empty: st.info('No bookings available for billing.')
    else:
        bid=st.selectbox('Choose booking',bookings.id.tolist(),format_func=lambda x:f"Booking #{x} · {bookings.loc[bookings.id==x,'name'].iloc[0]} · Room {bookings.loc[bookings.id==x,'number'].iloc[0]}")
        row=bookings[bookings.id==bid].iloc[0]
        nights=max(1,(date.fromisoformat(row.check_out)-date.fromisoformat(row.check_in)).days)
        room_total=nights*float(row.rate)
        food=query('SELECT COALESCE(SUM(line_total),0) AS total FROM food_orders WHERE booking_id=?',(int(bid),)).iloc[0,0]
        tax_rate=float(setting('tax_rate','5')); discount=st.number_input('Discount (₹)',min_value=0.0,value=0.0)
        tax=max(0,(room_total+float(food)-discount)*tax_rate/100); total=max(0,room_total+float(food)-discount)+tax
        x1,x2,x3,x4=st.columns(4); x1.metric('Nights',nights); x2.metric('Room charges',money(room_total)); x3.metric('Food charges',money(food)); x4.metric('Grand total',money(total))
        st.caption(f'Tax: {tax_rate:g}% · Tax amount: {money(tax)}')
        if st.button('Generate / Update Bill'):
            execute('INSERT INTO bills(booking_id,room_total,food_total,tax_rate,tax,discount,total) VALUES(?,?,?,?,?,?,?) ON CONFLICT(booking_id) DO UPDATE SET room_total=excluded.room_total,food_total=excluded.food_total,tax_rate=excluded.tax_rate,tax=excluded.tax,discount=excluded.discount,total=excluded.total',(int(bid),room_total,float(food),tax_rate,tax,discount,total))
            st.success('Bill generated successfully.')
    st.subheader('Billing History')
    st.dataframe(query('''SELECT bills.id AS Bill,bills.booking_id AS Booking,c.name AS Customer,bills.room_total AS Room_Total,bills.food_total AS Food_Total,bills.tax AS Tax,bills.discount AS Discount,bills.total AS Total,bills.created_at AS Created FROM bills JOIN bookings b ON b.id=bills.booking_id JOIN customers c ON c.id=b.customer_id ORDER BY bills.id DESC'''),use_container_width=True,hide_index=True)

elif page == 'Reports':
    st.title('Reports & Analytics')
    bills=query('SELECT * FROM bills'); bookings=query('SELECT * FROM bookings'); rooms=query('SELECT * FROM rooms')
    a,b,c=st.columns(3); a.metric('Revenue',money(bills.total.sum() if not bills.empty else 0)); b.metric('Bookings',len(bookings)); c.metric('Room occupancy',f"{(rooms.status=='Occupied').sum()}/{len(rooms)}")
    if not bills.empty:
        st.subheader('Revenue by bill'); st.bar_chart(bills.set_index('created_at')['total'])
    st.subheader('Booking report')
    report=query('''SELECT b.id AS Booking,c.name AS Customer,r.number AS Room,b.check_in AS Check_In,b.check_out AS Check_Out,b.status AS Status FROM bookings b JOIN customers c ON c.id=b.customer_id JOIN rooms r ON r.id=b.room_id ORDER BY b.id DESC''')
    st.dataframe(report,use_container_width=True,hide_index=True)
    if not report.empty: st.download_button('Download booking report (CSV)',report.to_csv(index=False),'royal_stay_bookings.csv','text/csv')

elif page == 'Settings':
    st.title('Hotel Settings')
    with st.form('settings'):
        hotel=st.text_input('Hotel name',setting('hotel_name',HOTEL_NAME)); tax=st.number_input('Tax rate (%)',min_value=0.0,max_value=100.0,value=float(setting('tax_rate','5')))
        if st.form_submit_button('Save Settings'):
            execute('INSERT INTO settings(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value',('hotel_name',hotel))
            execute('INSERT INTO settings(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value',('tax_rate',str(tax)))
            st.success('Settings saved.'); st.rerun()
    st.info('Default demo login: admin / admin123. Change the default credentials before using this application with real customer data.')

st.caption('Royal Stay Hotel & Resort · Management Portal')
