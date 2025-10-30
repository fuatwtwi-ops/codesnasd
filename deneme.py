"""Streamlabs scene switching interface.

This script provides a small interactive command line interface for
switching scenes in Streamlabs Desktop (or any OBS WebSocket compatible
client).

Usage:
    python deneme.py --host 127.0.0.1 --port 4455 --password secret

The tool connects to the OBS WebSocket API, lists all available scenes
and prompts the user to choose the scene that should be activated.
"""
from __future__ import annotations

import argparse
import asyncio
import base64
import getpass
import hashlib
import json
import sys
import uuid
from dataclasses import dataclass
from typing import Any, Dict, List, Optional

try:
    import websockets
except ImportError as exc:  # pragma: no cover - import guard for clearer error message
    raise SystemExit(
        "The 'websockets' package is required to run this tool. Install it with\n"
        "    pip install websockets\n"
    ) from exc


class ObsWebSocketError(RuntimeError):
    """Raised when the OBS WebSocket returns an error."""


@dataclass
class Scene:
    """Represents a scene entry from OBS."""

    name: str


class ObsWebSocketClient:
    """Minimal OBS WebSocket (v5) client tailored for scene management."""

    def __init__(
        self,
        host: str = "127.0.0.1",
        port: int = 4455,
        password: Optional[str] = None,
        *,
        event_subscriptions: int = 0,
    ) -> None:
        self._uri = f"ws://{host}:{port}"
        self._password = password
        self._event_subscriptions = event_subscriptions
        self._websocket: Optional[websockets.WebSocketClientProtocol] = None

    async def __aenter__(self) -> "ObsWebSocketClient":
        await self.connect()
        return self

    async def __aexit__(self, exc_type, exc, tb) -> None:
        await self.close()

    async def connect(self) -> None:
        if self._websocket and not self._websocket.closed:
            return

        self._websocket = await websockets.connect(self._uri)
        hello = json.loads(await self._websocket.recv())
        if hello.get("op") != 0:
            raise ObsWebSocketError("Unexpected handshake message from server")

        identify_payload = {
            "op": 1,
            "d": {
                "rpcVersion": hello["d"].get("rpcVersion", 1),
                "eventSubscriptions": self._event_subscriptions,
            },
        }

        auth_info = hello["d"].get("authentication")
        if auth_info:
            if not self._password:
                raise ObsWebSocketError("Server requires a password but none was provided")
            identify_payload["d"]["authentication"] = self._build_authentication_response(
                self._password, auth_info
            )

        await self._websocket.send(json.dumps(identify_payload))
        identified = json.loads(await self._websocket.recv())
        if identified.get("op") != 2:
            raise ObsWebSocketError("Failed to authenticate with OBS WebSocket")

    async def close(self) -> None:
        if self._websocket and not self._websocket.closed:
            await self._websocket.close()
        self._websocket = None

    async def request(self, request_type: str, request_data: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        if not self._websocket:
            raise ObsWebSocketError("Not connected to OBS WebSocket")

        request_id = str(uuid.uuid4())
        payload = {
            "op": 6,
            "d": {
                "requestType": request_type,
                "requestId": request_id,
                "requestData": request_data or {},
            },
        }
        await self._websocket.send(json.dumps(payload))

        while True:
            response = json.loads(await self._websocket.recv())
            op_code = response.get("op")

            # Ignore events (opcode 5) or other message types that are not direct responses.
            if op_code != 7:
                continue

            data = response["d"]
            if data.get("requestId") != request_id:
                continue

            status = data.get("requestStatus", {})
            if status.get("code") != 100:
                raise ObsWebSocketError(status.get("comment", "Unknown error from OBS"))
            return data.get("responseData", {})

    async def get_scenes(self) -> List[Scene]:
        response = await self.request("GetSceneList")
        scenes = [Scene(item["sceneName"]) for item in response.get("scenes", [])]
        return scenes

    async def set_current_scene(self, scene_name: str) -> None:
        await self.request("SetCurrentProgramScene", {"sceneName": scene_name})

    @staticmethod
    def _build_authentication_response(password: str, auth_info: Dict[str, str]) -> str:
        salt = auth_info.get("salt", "")
        challenge = auth_info.get("challenge", "")

        secret_hash = hashlib.sha256((password + salt).encode("utf-8")).digest()
        secret = base64.b64encode(secret_hash).decode("utf-8")
        auth_hash = hashlib.sha256((secret + challenge).encode("utf-8")).digest()
        return base64.b64encode(auth_hash).decode("utf-8")


async def interactive_scene_selector(client: ObsWebSocketClient) -> None:
    scenes = await client.get_scenes()
    if not scenes:
        print("Aucune scène disponible.")
        return

    print("Scènes disponibles :")
    for index, scene in enumerate(scenes, start=1):
        print(f"  {index}. {scene.name}")

    while True:
        try:
            raw_choice = input("Sélectionnez la scène à activer (q pour quitter) : ").strip()
        except EOFError:
            print()
            break

        if raw_choice.lower() in {"q", "quit", "exit"}:
            break

        if not raw_choice.isdigit():
            print("Veuillez entrer un numéro valide ou 'q' pour quitter.")
            continue

        choice = int(raw_choice)
        if not (1 <= choice <= len(scenes)):
            print("Numéro invalide. Réessayez.")
            continue

        selected_scene = scenes[choice - 1]
        await client.set_current_scene(selected_scene.name)
        print(f"La scène '{selected_scene.name}' a été activée.")


def parse_args(argv: List[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Interface de changement de scènes Streamlabs/OBS")
    parser.add_argument("--host", default="127.0.0.1", help="Adresse du serveur WebSocket (défaut: 127.0.0.1)")
    parser.add_argument("--port", type=int, default=4455, help="Port du serveur WebSocket (défaut: 4455)")
    parser.add_argument(
        "--password",
        help="Mot de passe du serveur WebSocket. Laisser vide pour saisir de manière sécurisée si nécessaire.",
    )
    return parser.parse_args(argv)


def main(argv: Optional[List[str]] = None) -> int:
    args = parse_args(argv or sys.argv[1:])
    password = args.password
    if password is None:
        password = getpass.getpass("Mot de passe WebSocket (laisser vide si aucun) : ") or None

    client = ObsWebSocketClient(host=args.host, port=args.port, password=password)

    try:
        asyncio.run(run(client))
    except ObsWebSocketError as error:
        print(f"Erreur : {error}", file=sys.stderr)
        return 1
    except OSError as error:
        print(f"Impossible de se connecter au serveur WebSocket : {error}", file=sys.stderr)
        return 1
    return 0


async def run(client: ObsWebSocketClient) -> None:
    async with client:
        await interactive_scene_selector(client)


if __name__ == "__main__":
    raise SystemExit(main())
