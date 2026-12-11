import os

from fastapi import Header, HTTPException
from google.auth.transport import requests as google_requests
from google.oauth2 import id_token

FIREBASE_PROJECT_ID = os.environ["FIREBASE_PROJECT_ID"]
_request = google_requests.Request()


def authenticate_user(authorization = Header(default=None)):
    if authorization is None or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Missing or invalid Authorization header")

    token = authorization[7:]

    try:
        claims = id_token.verify_firebase_token(token, _request, audience=FIREBASE_PROJECT_ID)
    except ValueError:
        raise HTTPException(status_code=401, detail="Invalid or expired token")

    if claims is None or claims.get("iss") != f"https://securetoken.google.com/{FIREBASE_PROJECT_ID}":
        raise HTTPException(status_code=401, detail="Invalid token issuer")

    return claims["sub"]

def authenticate_claims(authorization: str | None = Header(default=None)) -> dict:
    if authorization is None or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Missing or invalid Authorization header")
    try:
        claims = id_token.verify_firebase_token(authorization[7:], _request, audience=FIREBASE_PROJECT_ID)
    except ValueError:
        raise HTTPException(status_code=401, detail="Invalid or expired token")
    if claims is None or claims.get("iss") != f"https://securetoken.google.com/{FIREBASE_PROJECT_ID}":
        raise HTTPException(status_code=401, detail="Invalid token issuer")
    return claims