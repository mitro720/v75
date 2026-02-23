import websocket
import json
import ssl

# --- CONFIGURATION ---
# 🔴 PASTE YOUR WORKING TOKEN BELOW 🔴
API_TOKEN = "fWIWpzbSaNVsuPT" 
SYMBOL = "R_75" 

def on_open(ws):
    print("✅ Connection Opened! Logging in...")
    # Send Authorization
    auth_req = json.dumps({"authorize": API_TOKEN})
    ws.send(auth_req)

def on_message(ws, message):
    data = json.loads(message)

    # 1. HANDLE SUCCESSFUL LOGIN
    if 'msg_type' in data and data['msg_type'] == 'authorize':
        print(f"🔓 Login Success! Account: {data['authorize']['loginid']}")
        print(f"💰 Balance: {data['authorize']['balance']} USD")
        
        # Now that we are logged in, ASK FOR TICKS
        print(f"📡 Subscribing to {SYMBOL}...")
        subscribe_req = json.dumps({"ticks": SYMBOL, "subscribe": 1})
        ws.send(subscribe_req)

    # 2. HANDLE PRICE UPDATES (TICKS)
    if 'msg_type' in data and data['msg_type'] == 'tick':
        price = data['tick']['quote']
        epoch = data['tick']['epoch']
        # This prints the live price to your screen
        print(f"📊 {SYMBOL}: {price}")

    # 3. HANDLE ERRORS
    if 'error' in data:
        print(f"❌ Error: {data['error']['message']}")

def on_error(ws, error):
    print(f"⚠️ System Error: {error}")

def on_close(ws, close_status_code, close_msg):
    print("🔌 Connection Closed")

# --- MAIN EXECUTION ---
if __name__ == "__main__":
    socket_url = "wss://ws.binaryws.com/websockets/v3?app_id=1089"
    ws = websocket.WebSocketApp(
        socket_url,
        on_open=on_open,
        on_message=on_message,
        on_error=on_error,
        on_close=on_close
    )
    ws.run_forever(sslopt={"cert_reqs": ssl.CERT_NONE})