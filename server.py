import asyncio
import websockets
import json
import secrets

users = {}
busy = set()
rooms = {}

async def handler(websocket):
    user_id = None
    
    try:
        async for raw in websocket:
            msg = json.loads(raw)
            type = msg.get("type")
            
            if type == "auth":
                user_id = msg.get("data", {}).get("user_id")
                if not user_id:
                    await send(websocket, "error", {"reason": "INVALID_USER"})
                    return

                users[user_id] = websocket
                await send(websocket, "auth", {"user_id": user_id})
            else:
                await handle_message(user_id, msg)
    except websockets.exceptions.ConnectionClosed as e:
        print(f"Client disconnected: {websocket.remote_address}")
    finally:
        if user_id:
            users.pop(user_id, None)

            for room_id in list(rooms):
                if user_id in rooms[room_id]:
                    members = rooms[room_id]
                    
                    for uid in members:
                        if uid != user_id:
                            await send_to_user(uid, "call.ended", {"room_id": room_id})
                            busy.discard(uid)
                            
                    rooms.pop(room_id, None)   


async def handle_message(user_id, msg):
    type = msg.get("type")
    data = msg.get("data") or {}

    # 통화 요청
    if type == "call.request":
        to_user = data.get("to_user_id")

        if not to_user or to_user not in users:
            await send_to_user(user_id, "error", {"reason": "USER_OFFLINE"})
            return
        if user_id in busy or to_user in busy:
            await send_to_user(user_id, "error", {"reason": "USER_BUSY"})
            return

        busy.add(user_id)
        busy.add(to_user)
        room_id = secrets.token_urlsafe(12)
        rooms[room_id] = [user_id, to_user]

        await send_to_user(to_user, "call.incoming", {"room_id": room_id, "from_user_id": user_id, "to_user_id": to_user})
        await send_to_user(user_id, "call.ringing", {"room_id": room_id, "from_user_id": user_id, "to_user_id": to_user})
        return

    # 통화 수락
    if type == "call.accept":
        room_id = data.get("room_id")
        if not room_id:
            return
        
        members = rooms.get(room_id, [])
        for uid in members:
            print(uid, user_id)
            print({
                "room_id": room_id, 
                "role": "callee" if uid == user_id else "caller",
                "from_user_id": members[0],
                "to_user_id": members[1],
            })
            await send_to_user(
                uid, 
                "call.ready", 
                {
                    "room_id": room_id, 
                    "role": "callee" if uid == user_id else "caller",
                    "from_user_id": members[0],
                    "to_user_id": members[1],
                }
            )
        return

    # 통화 종료
    if type == "call.end":
        room_id = data.get("room_id")
        if not room_id:
            return
        
        members = rooms.get(room_id, [])
        for uid in members:
            await send_to_user(uid, "call.ended", {"roomId": room_id})
            busy.discard(uid)
            
        rooms.pop(room_id, None)
        return

    # WebRTC 시그널링
    if type in ("webrtc.offer", "webrtc.answer", "webrtc.candidate"):
        room_id = data.get("room_id")
        if not room_id or room_id not in rooms:
            await send_to_user(user_id, "webrtc.error", {"reason": "ROOM_NOT_FOUND"})
            return
        
        members = rooms.get(room_id, [])
        for uid in members:
            if uid == user_id:
                continue
            print(uid, type, {**data, "user_id": uid})
            await send_to_user(uid, type, {**data, "user_id": uid})
        return
        
        
async def send(websocket, type, data):
    await websocket.send(json.dumps({"type": type, "data": data}))
    
    
async def send_to_user(user_id: str, type_: str, data: dict):
    ws = users.get(user_id)
    if ws:
        await send(ws, type_, data)


async def main():
    async with websockets.serve(
        handler,
        "0.0.0.0",
        10443,
        ping_interval=15,
        ping_timeout=15
    ):
        await asyncio.Future()

if __name__ == "__main__":
    asyncio.run(main())