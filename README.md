# BSMTS

bsmts (read as basements) stands for Basic Store ManagemenT System.

Course Project for InfoSec I Fall 2026 @ AUCA.

Planning further development and deployment.


## Architecture

Built using:
* Flask application
* psycopg3
* PostgreSQL
* jinja2 frontend templates
* Gunicorn server
* nginx server as proxy HTTPS provider, basic request limiter
* Dockerized


## Run it

    cp .env.example .env          # then edit the two values
    # certificate (self-signed, for the demo)
    mkdir -p nginx/certs
    openssl req -x509 -nodes -newkey rsa:2048 -days 365 \
      -keyout nginx/certs/key.pem -out nginx/certs/cert.pem -subj "/CN=localhost"
    docker compose up --build -d
    # open https://localhost  (the browser warns about the self-signed certificate: expected)

## Demo accounts present in the database

| login | password | role |
|-------|----------|------|
| admin  | admin123     | admin |
| lara_croft  | 12341234     | hr |
| larry420  | TODO     | sales_manager |

## Security features

| Feature | Attack it stops 
|---------|-----------------
| Password hashing (scrypt) | stolen plaintext passwords | back/server.py |
| Parameterized SQL (%s) | SQL injection |
| CSRF tokens | CSRF attacks
| Cookie flags HttpOnly / Secure / SameSite | session theft, CSRF 
| Server-side field allowlist | mass assignment / privilege escalation 
| Role check on every route | broken access control 
| Session version + idle/absolute timeout | stale or stolen sessions |
| Rate limiting, timeouts, body limit | brute force, flooding, slow clients 
| Isolated database network | direct database access 


## Limitations

- self-signed certificate
- rate limits are per IP; nginx only blunts small floods, real DDoS protection is not implemented
- no 2FA
- changing your own password does not ask for the old one
