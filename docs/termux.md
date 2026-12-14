# Guía para Android (Termux)

Configuración probada: PostgreSQL 18.7 en Termux y Python 3.13 en una distribución proot. Se usa [core-termux](https://devcorex-web.vercel.app/) para instalar PostgreSQL.

## 1. PostgreSQL (en Termux, fuera de proot)

`pkg` no se puede ejecutar como root, así que este paso no funciona dentro de proot.

```bash
core install db --postgresql
core pg init
core pg start
pg_ctl -D $PREFIX/var/lib/postgresql status   # confirma que está en marcha
createdb electra
whoami                                        # tu usuario de PostgreSQL
```

## 2. El proyecto (en proot)

Sigue la "Puesta en marcha" del [README](../README.md). En `.env`, usa el usuario que devolvió `whoami` en Termux:

```
DATABASE_URL=postgresql+psycopg://u0_aXXX@localhost:5432/electra
```

## Problemas conocidos

### `library "libssl.so.4" not found` al ejecutar `core pg init`

El paquete `libpq` se compiló contra un OpenSSL más nuevo que el instalado. Actualiza todos los paquetes:

```bash
pkg update
apt-get -s upgrade | grep -E 'openssl|^Remv'   # simulación: revisa que no elimine nada que uses
pkg upgrade
```

No crees enlaces simbólicos entre versiones de `libssl`: no son compatibles.

### `core pg start` dice que arrancó, pero no hay conexión

En core-termux 4.27.2 ese mensaje aparece aunque el arranque falle. Comprueba con `pg_ctl ... status` y revisa `~/.cache/core-termux/postgresql.log`.

### `core pg create <nombre>` responde "Database name required"

Es un fallo de core-termux 4.27.2. Usa `createdb <nombre>`.

### El servidor web se detiene solo

Android puede matar procesos en segundo plano. Vuelve a ejecutar `python main.py`; si también se cerró Termux, ejecuta antes `core pg start`.
