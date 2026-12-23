#!/bin/bash
# setup_ssl.sh
# Genera un certificado SSL autofirmado (cert.pem) para HAProxy con SAN configurable.
set -euo pipefail

SSL_CN="${SSL_CN:-localhost}"
SSL_IP="${SSL_IP:-127.0.0.1}"

echo "Generando certificado SSL autofirmado (haproxy/cert.pem) para CN=${SSL_CN}, IP=${SSL_IP}..."

cd haproxy

cat > san.cnf <<EOF
[req]
default_bits       = 2048
distinguished_name = req_distinguished_name
x509_extensions    = v3_req
prompt             = no

[req_distinguished_name]
C  = MX
ST = Queretaro
L  = Queretaro
O  = PriorityPulse
CN = ${SSL_CN}

[v3_req]
subjectAltName = @alt_names

[alt_names]
DNS.1 = ${SSL_CN}
DNS.2 = localhost
IP.1 = ${SSL_IP}
EOF

openssl req -x509 -newkey rsa:2048 -keyout key.pem -out cert_only.pem -days 365 -nodes -config san.cnf

cat cert_only.pem key.pem > cert.pem
rm -f key.pem cert_only.pem san.cnf

echo "==========================================================="
echo "Certificado generado exitosamente en: haproxy/cert.pem"
echo "==========================================================="

cd ..
if docker compose ps -q haproxy 2>/dev/null | grep -q .; then
    echo "Reiniciando el contenedor de HAProxy para aplicar el certificado..."
    docker compose restart haproxy
    echo "HAProxy reiniciado exitosamente."
else
    echo "HAProxy no está corriendo aún; el certificado se aplicará al iniciar 'docker compose up -d'."
fi
