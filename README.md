# Priority Pulse

![CI](https://github.com/Crayo0n/Priority-Pulse/actions/workflows/ci.yml/badge.svg)
![FastAPI](https://img.shields.io/badge/FastAPI-0.103+-009688?logo=fastapi&logoColor=white)
![Flask](https://img.shields.io/badge/Flask-3.0-000000?logo=flask&logoColor=white)
![Laravel](https://img.shields.io/badge/Laravel-Admin_BI-FF2D20?logo=laravel&logoColor=white)
![React Native](https://img.shields.io/badge/React_Native-Expo_54-61DAFB?logo=react&logoColor=black)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-15-4169E1?logo=postgresql&logoColor=white)
![Docker](https://img.shields.io/badge/Docker-Compose-2496ED?logo=docker&logoColor=white)
![HAProxy](https://img.shields.io/badge/HAProxy-2.8-106DA9)
![Grafana](https://img.shields.io/badge/Observability-Prometheus_%2B_Grafana-F46800?logo=grafana&logoColor=white)
![License](https://img.shields.io/badge/License-MIT-green)

**Priority Pulse** es una plataforma distribuida de productividad gamificada (gestión de tareas, rutinas, rachas, XP, niveles, medallas y amistades) diseñada con **arquitectura multi-servicio**, **alta disponibilidad mediante balanceo de carga**, **seguridad en profundidad** y **observabilidad en tiempo real**.

El ecosistema conecta tres clientes (web de usuario en **Flask**, app móvil en **React Native / Expo** y panel administrativo/BI en **Laravel**) con una API REST versionada en **FastAPI + PostgreSQL**, desplegada detrás de **HAProxy (TLS + Round-Robin)** y monitoreada con **Prometheus**, **Grafana** y un **exporter de Docker personalizado**.

---

## Arquitectura del Sistema

```mermaid
flowchart TB
    subgraph Clients["Clientes"]
        WebUser["Navegador Web (Usuario)"]
        MobileApp["App Móvil (React Native / Expo)"]
        AdminBrowser["Navegador Web (Administrador)"]
    end

    subgraph PublicNet["Red Pública (public_net)"]
        HAProxy["HAProxy 2.8 — TLS + Round-Robin (:80/:443/:8404)"]
        Laravel["Laravel Admin BI — :8080"]
        Grafana["Grafana — Dashboards de Tráfico y Contenedores (:3000)"]
    end

    subgraph PrivateNet["Red Privada (private_net)"]
        subgraph WebTier["Capa Web Cliente"]
            Flask1["flask1 :5000"]
            Flask2["flask2 :5000"]
        end

        subgraph APITier["Capa API Core"]
            API1["api1 (FastAPI) :8000"]
            API2["api2 (FastAPI) :8000"]
        end

        PG["PostgreSQL 15 — :5432"]

        subgraph Observability["Observabilidad y Métricas"]
            Prom["Prometheus :9090"]
            DockerExp["docker_exporter (Custom Python) — :8085"]
            NodeExp["node_exporter :9100"]
            PGExp["postgres_exporter :9187"]
        end
    end

    WebUser -->|HTTPS| HAProxy
    MobileApp -->|REST + JWT + API Key| HAProxy
    AdminBrowser -->|HTTP| Laravel

    HAProxy -->|/ -> Round-Robin| Flask1
    HAProxy -->|/ -> Round-Robin| Flask2
    HAProxy -->|/api/v1 -> Round-Robin| API1
    HAProxy -->|/api/v1 -> Round-Robin| API2

    Flask1 -->|/api/v1| HAProxy
    Flask2 -->|/api/v1| HAProxy
    Laravel -->|Proxy API + RBAC Admin| API1

    API1 --> PG
    API2 --> PG

    Prom -->|scrape| HAProxy
    Prom -->|scrape| DockerExp
    Prom -->|scrape| NodeExp
    Prom -->|scrape| PGExp
    Grafana -->|PromQL| Prom
```

---

## Stack Tecnológico

| Capa | Tecnología | Rol en el sistema |
| :--- | :--- | :--- |
| **API Core** | FastAPI, SQLAlchemy 2.0, Pydantic v2, Alembic | API REST `/api/v1` en capas (`models`, `schemas`, `crud`, `endpoints`), migraciones y OpenAPI. |
| **Base de Datos** | PostgreSQL 15 | Persistencia relacional de usuarios, niveles, tareas, rutinas, XP, medallas y amistades. |
| **Web Cliente** | Flask 3, Jinja2, Flask-WTF, Flask-Limiter | Interfaz principal para usuarios con protección CSRF, sesiones HttpOnly y consumo de la API. |
| **Panel Admin BI** | Laravel (PHP 8.4), Apache, Blade | Panel de analítica, gestión de usuarios, catálogo de niveles/medallas y reportes PDF. |
| **App Móvil** | React Native, Expo SDK 54, AsyncStorage | Cliente nativo con navegación por pestañas, Google Sign-In, avatares y notificaciones Expo Push. |
| **Balanceo & TLS** | HAProxy 2.8 | Terminación SSL/TLS, redirección HTTP→HTTPS y balanceo Round-Robin entre réplicas. |
| **Observabilidad** | Prometheus, Grafana, `node_exporter`, `postgres_exporter`, `docker_exporter` | Métricas de CPU/memoria/red por contenedor, tráfico HAProxy y salud de PostgreSQL. |
| **Calidad & CI** | Pytest, HTTPX, Ruff, GitHub Actions | Pruebas automatizadas de seguridad y gamificación, linting y validación de Docker Compose. |

---

## Aspectos Destacados de Seguridad e Ingeniería

- **Defensa en profundidad (`API Key` + `JWT`):** Los endpoints protegidos exigen cabecera `x-api-key` y token Bearer JWT firmado (`HS256`) con expiración configurable.
- **RBAC y protección contra IDOR/BOLA:** Validación estricta de propiedad (`usuario_actual.id == recurso.usuario_id`) y rol (`admin`) en tareas, rutinas, notificaciones, historial XP, contraseñas y solicitudes de amistad.
- **Prevención de escalación de privilegios (Mass Assignment):** El campo `rol` está excluido de `UsuarioCreate` y el registro público siempre asigna `rol="user"`.
- **Idempotencia anti-farmeo de XP:** El campo `xp_otorgada` en tareas evita obtener XP o rachas duplicadas al alternar el estado `pendiente ↔ completada`.
- **Validación de archivos subidos:** Tanto FastAPI como Flask validan extensión (`.jpg`, `.jpeg`, `.png`, `.webp`, `.gif`), tipo MIME y tamaño máximo de 5 MB para avatares.
- **Rate Limiting configurable:** `SlowAPI` en FastAPI (con manejador HTTP `429` JSON personalizado) y `Flask-Limiter` en rutas sensibles (`/login`, `/registro`).
- **Configuración segura:** Sin claves privadas, archivos `.env`, ni credenciales personales rastreadas en Git; CORS restringido por variable de entorno y endpoints `/health` dedicados para healthchecks de contenedores.

---

## Inicio Rápido (Docker Compose)

### 1. Clonar el repositorio y configurar entorno

```bash
git clone https://github.com/Crayo0n/Priority-Pulse.git
cd Priority-Pulse
cp .env.example .env
```

Edita `.env` y reemplaza los valores de ejemplo por secretos reales (por ejemplo, genera `LARAVEL_APP_KEY` con `echo "base64:$(openssl rand -base64 32)"`).

### 2. Generar el certificado SSL local para HAProxy

```bash
chmod +x setup_ssl.sh
./setup_ssl.sh
```

> Puedes personalizar el hostname o IP con variables de entorno: `SSL_CN=mi-host.local SSL_IP=192.168.1.10 ./setup_ssl.sh`. El archivo `haproxy/cert.pem` está ignorado por Git.

### 3. Levantar toda la arquitectura

```bash
docker compose up --build -d
```

### 4. Poblar la base de datos con datos de demostración

```bash
docker compose exec api1 python seed.py
```

#### Servicios y puertos expuestos

| Servicio | URL local | Descripción |
| :--- | :--- | :--- |
| **Web Usuario (via HAProxy)** | `https://localhost` | Interfaz principal Flask balanceada (`flask1`, `flask2`) |
| **API Docs (Swagger)** | `https://localhost/docs` | Documentación interactiva OpenAPI de FastAPI |
| **API Directa (api1 / api2)** | `http://localhost:8088` / `:8089` | Réplicas FastAPI y endpoint `/health` |
| **Panel Admin BI (Laravel)** | `http://localhost:8080` | Gestión administrativa y analítica |
| **Grafana** | `http://localhost:3000` | Dashboards pre-provisionados (tráfico y contenedores) |
| **HAProxy Stats / Metrics** | `http://localhost:8404` | Estadísticas en vivo y métricas Prometheus |
| **Prometheus** | `http://localhost:9090` | Recolección y consultas PromQL |

#### Cuentas de demostración (`seed.py`)

| Rol | Correo | Contraseña |
| :--- | :--- | :--- |
| **Administrador** | `admin@prioritypulse.com` | `admin123` |
| **Usuario Demo 1** | `juan@example.com` | `password123` |
| **Usuario Demo 2** | `maria@example.com` | `password123` |

---

## App Móvil (`mobile/`)

```bash
cd mobile
cp .env.example .env
# Ajusta EXPO_PUBLIC_API_URL a la IP local de tu equipo y EXPO_PUBLIC_API_KEY igual que en el backend
npm install
npm start
```

---

## Migraciones de Base de Datos (Alembic)

```bash
cd FastAPI
alembic upgrade head
```

---

## Pruebas Automatizadas y Linting

La suite de **Pytest** utiliza una base de datos SQLite temporal aislada, por lo que no requiere PostgreSQL ni Docker en ejecución:

```bash
cd FastAPI
pip install -r requirements.txt -r requirements-dev.txt
ruff check app tests
pytest -v
```

### Cobertura de pruebas actual
- Healthchecks (`/health`, `/api/v1/status/`) y validación obligatoria de `x-api-key`.
- Registro de usuarios (`201`), prevención de duplicados (`400`) y bloqueo de escalación de privilegios (`rol="admin"` ignorado).
- Autenticación JWT, RBAC de administrador (`/login/admin`, `/analitica/dashboard`) y protección IDOR en tareas, rutinas, contraseñas y estado OAuth.
- Validación de subida de avatares (rechazo de extensiones peligrosas, aceptación de imágenes válidas).
- Rate limiting (`429`).
- Flujo completo de gamificación: completar tarea → incremento de XP y racha → subida de nivel → desbloqueo automático de medalla → idempotencia anti-farmeo → leaderboard → aceptación de solicitud de amistad (ruta móvil).

---

## Estructura del Repositorio

```text
Priority-Pulse/
├── .github/workflows/ci.yml   # Pipeline CI (Ruff, Pytest, Flask smoke, Compose validation)
├── FastAPI/                   # API REST v1, modelos SQLAlchemy, Alembic, seed y suite Pytest
├── Flask/                     # Cliente web para usuarios (Jinja2 + CSRF + Limiter)
├── Laravel/                   # Panel administrativo BI (PHP 8.4 + Apache)
├── mobile/                    # Aplicación móvil en React Native (Expo SDK 54)
├── haproxy/                   # Configuración de balanceo Round-Robin y TLS
├── prometheus/                # Configuración de scraping de métricas
├── grafana/                   # Provisioning automático de datasource y dashboards
├── docker_exporter/           # Exporter personalizado en Python para stats de contenedores
├── docker-compose.yml         # Orquestación de las 2 redes (public_net / private_net)
├── .env.example               # Plantilla documentada de variables de entorno
├── setup_ssl.sh               # Generador local de certificados autofirmados con SAN
├── setup_firewall.sh          # Script de endurecimiento UFW + Fail2ban para Ubuntu
└── LICENSE                    # Licencia MIT
```

---

## Licencia

Este proyecto está bajo la licencia **MIT**. Consulta el archivo [LICENSE](LICENSE) para más detalles.

Desarrollado por **Mauricio Rodriguez Molina** ([@Crayo0n](https://github.com/Crayo0n)).
