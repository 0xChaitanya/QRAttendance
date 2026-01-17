from datetime import timedelta
from flask import Flask, render_template, request, redirect, url_for, abort, Response, session, jsonify, make_response
from google.oauth2 import id_token
from google.auth.transport import requests as grequests
from supabase import create_client, Client
import postgrest
import uuid
import datetime
import math
import requests

app = Flask(__name__)

GOOGLE_CLIENT_ID = "467505024589-eqk0ptsillnfeg9s2s9acf1d0bqaapnr.apps.googleusercontent.com"

#-----------------------------------Supabase---------------------------------------
url = "https://hropqtxmmpfkrmzqvsqb.supabase.co"
key = "sb_publishable_Zzz9Q6XdQAgqzo2qqQUt4A_FeTEbzpt"
key_service_role = "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJpc3MiOiJzdXBhYmFzZSIsInJlZiI6Imhyb3BxdHhtbXBma3JtenF2c3FiIiwicm9sZSI6InNlcnZpY2Vfcm9sZSIsImlhdCI6MTc2ODU4MTE0NiwiZXhwIjoyMDg0MTU3MTQ2fQ.TMUdjXuZtatVGXzvr2BJmvtpAMTHW0nPkV1Dys3LGyU"

supabase = create_client(url, key)
supabase_insert = create_client(url, key_service_role)
#----------------------------------------------------------------------------------

user = ""

production = {
    "days" : 365,
    "secure" : True
}

development = {
    "minutes" : 10,
    "secure" : False
}

url = "https://hropqtxmmpfkrmzqvsqb.supabase.co/rest/v1/authentication"

API_KEY = "sb_publishable_Zzz9Q6XdQAgqzo2qqQUt4A_FeTEbzpt"

headers = {
    "apikey": API_KEY,
    "Authorization": f"Bearer {API_KEY}",
    "Accept": "application/json"
}

def within_radius(lat1, lon1, lat2, lon2, radius_km=0.5): #Haversine Formula : shortest distance between two points on a sphere
    R = 6371  # Earth radius in km

    lat1, lon1, lat2, lon2 = map(math.radians, [lat1, lon1, lat2, lon2])

    dlat = lat2 - lat1
    dlon = lon2 - lon1

    a = math.sin(dlat/2)**2 + math.cos(lat1)*math.cos(lat2)*math.sin(dlon/2)**2
    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1-a))

    distance = R * c
    return distance <= radius_km

#------------------------------------------database query functions---------------------------------------
def verify_google_id(google_id):
    response = (supabase.table("authentication")
                .select("*")
                .eq("google_id", google_id)
                .execute())
    
    if (response.data == []): return False
    return True

def get_name(session_id):
    response = (supabase.table("authentication")
                .select("name")
                .eq("session_id", session_id)
                .execute())
    
    return response.data[0]["name"]

def get_email(session_id):
    response = (supabase.table("authentication")
                .select("google_id")
                .eq("session_id", session_id)
                .execute())
    
    return response.data[0]["google_id"]

def update_session_id(email_id, new_session_id):
    supabase.table("authentication").update({"session_id" : new_session_id}).eq("google_id", email_id).execute()

def mark_attendance(session_id):
    '''get email id from session_id stored in cache'''
    '''exception is handled later'''
    response = (supabase_insert.table("attendance")
            .insert({"google_id" : get_email(session_id), "time" : datetime.datetime.now().isoformat(), "date" : datetime.date.today().isoformat()})
            .execute()
            )
#-----------------------------------------------------------------------------------------------------
@app.route("/")
def start():
    return render_template("check_location.html")

@app.route("/location", methods=['POST'])
def location():
    global user
    """Receives location data from the client-side JavaScript."""
    latitude = request.form.get("latitude")
    longitude = request.form.get("longitude")

    center_lat = 28.603331 #hard-coded
    center_long = 77.070219 #hard-coded

    if (within_radius(center_lat, center_long, float(latitude), float(longitude))):
        session_id = request.cookies.get("chaitanya_auth_session_id")
        if (session_id is None):
            return render_template("authentication.html")
        try:
            mark_attendance(session_id)
        except postgrest.exceptions.APIError as e:
            print(e)
            return redirect("/attendance_duplicate")
        user = get_name(session_id)
        return redirect("/attendance_success") #to be changed
    else: 
        return redirect("/invalid_location") #to be changed

@app.route("/invalid_user")
def invalid_user():
    return render_template("invalid_user.html")

@app.route("/attendance_success")
def attendance_success():
    return render_template("attendance_success.html", username=user)

@app.route("/attendance_duplicate")
def attendance_duplicate():
    return render_template("attendance_duplicate.html", username=user)

@app.route("/invalid_location")
def invalid_location():
    return render_template("invalid_location.html")

@app.route("/error")
def some_error():
    return render_template("error.html")

@app.route("/login", methods=["POST"])
def login():
    global user
    token = request.json.get("id_token")

    try:
        idinfo = id_token.verify_oauth2_token(token, grequests.Request(), GOOGLE_CLIENT_ID)

    except ValueError:
        return jsonify({"success" : False}), 401
    
    email = idinfo["email"]
    try:
        if (verify_google_id(email) is False):
            print("executed this")
            return jsonify({
                "success" : False,
                "redirect" : "/invalid_user",
            }), 401
    except  postgrest.exceptions.APIError:
        return redirect("error")
    
    google_id = idinfo["sub"]
    name = idinfo.get("name")
    session_id = str(uuid.uuid4())

    user = name

    expiry = datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(minutes = development["minutes"]) #

    # store session_id, expiry, google_id in database

    response = make_response(jsonify({"success" : True, "redirect" : "/attendance_success"}))
    
    try:
        update_session_id(email, session_id)
    except postgrest.exceptions.APIError:
        return redirect("/error")

    response.set_cookie(
        "chaitanya_auth_session_id",
        session_id,
        # httponly = True,
        secure = production["secure"],
        path="/",
        expires = expiry
    )

    return response
