import asyncio
import websockets
import json
import os
from dotenv import load_dotenv

# Load passwords from the .env vault
load_dotenv()
API_TOKEN = os.getenv("DERIV_API_TOKEN")
APP_ID = os.getenv("DERIV_APP_ID")

async def test_connection():
    url = f"wss://ws.binaryws.com/websockets/v3?app_id={APP_ID}"
    
    print(f"🔌 Connecting to Deriv...")
    
    async with websockets.connect(url) as websocket:
        print("✅ Socket Open!")
        
        # 1. Authorize (Login)
        auth_req = json.dumps({"authorize": API_TOKEN})
        await websocket.send(auth_req)
        response = await websocket.recv()
        data = json.loads(response)
        
        if "error" in data:
            print(f"❌ Login Failed: {data['error']['message']}")
            return

        print(f"✅ Login Success! Account: {data['authorize']['loginid']}")
        
        # 2. Ping
        await websocket.send(json.dumps({"ping": 1}))
        pong = await websocket.recv()
        print(f"🏓 Server says: {pong}")

# Run the test
if __name__ == "__main__":
    asyncio.run(test_connection())