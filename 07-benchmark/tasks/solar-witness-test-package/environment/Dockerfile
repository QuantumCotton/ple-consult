# === IDENTITY BASE STAGE (shared by builder + runtime) ===
FROM python:3.13-slim-trixie AS base

# Install runtime dependencies — creates all system accounts
RUN apt-get update \
 && apt-get install -y --no-install-recommends acl ca-certificates catdoc curl default-jre-headless default-mysql-server ffmpeg file fonts-dejavu-core freecad gdal-bin gettext-base ghostscript git gmsh gnupg2 graphviz imagemagick libboost-all-dev libcap2-bin libeigen3-dev libffi-dev libffi8 libfontconfig1 libgdal-dev libgdbm6t64 libgeos-dev libgirepository1.0-dev libgmp10 libhdf5-dev libncurses6 libpq5 libreadline8t64 libreoffice-calc libreoffice-impress libreoffice-writer libsndfile1-dev libssl3t64 libxml2 libxslt1.1 libyaml-0-2 lsb-release netcat-openbsd nginx nodejs npm openssl pandoc php php-apcu php-bcmath php-bz2 php-cli php-curl php-fpm php-gd php-gmp php-imagick php-intl php-mbstring php-pgsql php-redis php-xml php-zip poppler-utils portaudio19-dev postgresql-17 proj-bin proot python3 python3-bcrypt python3-markdown python3-pg8000 redis-server rsync socat tesseract-ocr unrtf unzip util-linux wget xvfb zlib1g \
 && rm -rf /var/lib/apt/lists/*

# === PARALLEL SERVICE BUILD BASE (uv + build deps) [svc_build_deps] ===
FROM base AS svc_build_deps

# Install build-time dependencies
RUN apt-get update \
 && apt-get install -y --no-install-recommends build-essential bzip2 cmake cron gnupg libgdbm-dev libgmp-dev libncurses-dev libpq-dev libreadline-dev libssl-dev libxml2-dev libxslt1-dev libyaml-dev pkg-config xz-utils zlib1g-dev \
 && rm -rf /var/lib/apt/lists/*

# Run build-time custom system dependency scripts
RUN CODENAME=$(lsb_release -cs 2>/dev/null || echo bookworm); echo "deb [trusted=yes] http://apt.postgresql.org/pub/repos/apt ${CODENAME}-pgdg main" > /etc/apt/sources.list.d/pgdg.list && apt-get update -qq 2>/dev/null || { echo 'deb [trusted=yes] http://apt.postgresql.org/pub/repos/apt bookworm-pgdg main' > /etc/apt/sources.list.d/pgdg.list && apt-get update -qq; } && apt-get install -y --no-install-recommends postgresql-13 postgresql-client-13 && (apt-get install -y --no-install-recommends postgresql-contrib-13 2>/dev/null || true)

# Install uv package manager
RUN python3 -m pip install --no-cache-dir --break-system-packages uv

# === SERVICE BUILD STAGE: Filesystem ===
FROM svc_build_deps AS svc_install_filesystem

# Copy filesystem source
COPY tools/mcp_servers/filesystem/ /app/tools/mcp_servers/filesystem/

# Normalize copied code readability across unzip umask variants
RUN chmod -R a+rX /app/tools/mcp_servers/filesystem 2>/dev/null || true

# Install: Filesystem
RUN --mount=type=secret,id=github_token,required=false export UV_GITHUB_TOKEN=$(cat /run/secrets/github_token 2>/dev/null) && if [ -n "$UV_GITHUB_TOKEN" ]; then git config --global url."https://x-access-token:${UV_GITHUB_TOKEN}@github.com/".insteadOf "https://github.com/"; fi \
 && ( cd /app/tools/mcp_servers/filesystem && uv sync --frozen --all-extras ) \
 && rm -f ~/.gitconfig

# === SERVICE BUILD STAGE: Mail ===
FROM svc_build_deps AS svc_install_mail

# Copy mail source
COPY tools/mcp_servers/mail/ /app/tools/mcp_servers/mail/

# Normalize copied code readability across unzip umask variants
RUN chmod -R a+rX /app/tools/mcp_servers/mail 2>/dev/null || true

# Install: Mail
RUN --mount=type=secret,id=github_token,required=false export UV_GITHUB_TOKEN=$(cat /run/secrets/github_token 2>/dev/null) && if [ -n "$UV_GITHUB_TOKEN" ]; then git config --global url."https://x-access-token:${UV_GITHUB_TOKEN}@github.com/".insteadOf "https://github.com/"; fi \
 && ( cd /app/tools/mcp_servers/mail && uv sync --frozen --all-extras ) \
 && rm -f ~/.gitconfig

# === SERVICE BUILD STAGE: Calendar v2 ===
FROM svc_build_deps AS svc_install_calendar_v2

# Copy calendar_v2 source
COPY tools/mcp_servers/calendar_v2/ /app/tools/mcp_servers/calendar_v2/

# Normalize copied code readability across unzip umask variants
RUN chmod -R a+rX /app/tools/mcp_servers/calendar_v2 2>/dev/null || true

# Install: Calendar v2
RUN --mount=type=secret,id=github_token,required=false export UV_GITHUB_TOKEN=$(cat /run/secrets/github_token 2>/dev/null) && if [ -n "$UV_GITHUB_TOKEN" ]; then git config --global url."https://x-access-token:${UV_GITHUB_TOKEN}@github.com/".insteadOf "https://github.com/"; fi \
 && ( cd /app/tools/mcp_servers/calendar_v2 && uv sync --frozen --all-extras ) \
 && rm -f ~/.gitconfig

# === SERVICE BUILD STAGE: PDFs ===
FROM svc_build_deps AS svc_install_pdfs

# Copy pdfs source
COPY tools/mcp_servers/pdfs/ /app/tools/mcp_servers/pdfs/

# Normalize copied code readability across unzip umask variants
RUN chmod -R a+rX /app/tools/mcp_servers/pdfs 2>/dev/null || true

# Install: PDFs
RUN --mount=type=secret,id=github_token,required=false export UV_GITHUB_TOKEN=$(cat /run/secrets/github_token 2>/dev/null) && if [ -n "$UV_GITHUB_TOKEN" ]; then git config --global url."https://x-access-token:${UV_GITHUB_TOKEN}@github.com/".insteadOf "https://github.com/"; fi \
 && ( cd /app/tools/mcp_servers/pdfs && uv sync --frozen --all-extras ) \
 && rm -f ~/.gitconfig

# === SERVICE BUILD STAGE: Word v2 ===
FROM svc_build_deps AS svc_install_word_v2

# Copy word_v2 source
COPY tools/mcp_servers/word_v2/ /app/tools/mcp_servers/word_v2/

# Normalize copied code readability across unzip umask variants
RUN chmod -R a+rX /app/tools/mcp_servers/word_v2 2>/dev/null || true

# Install: Word v2
RUN --mount=type=secret,id=github_token,required=false export UV_GITHUB_TOKEN=$(cat /run/secrets/github_token 2>/dev/null) && if [ -n "$UV_GITHUB_TOKEN" ]; then git config --global url."https://x-access-token:${UV_GITHUB_TOKEN}@github.com/".insteadOf "https://github.com/"; fi \
 && ( cd /app/tools/mcp_servers/word_v2 && uv sync --frozen --all-extras ) \
 && rm -f ~/.gitconfig

# === SERVICE BUILD STAGE: Excel v2 ===
FROM svc_build_deps AS svc_install_excel_v2

# Copy excel_v2 source
COPY tools/mcp_servers/excel_v2/ /app/tools/mcp_servers/excel_v2/

# Normalize copied code readability across unzip umask variants
RUN chmod -R a+rX /app/tools/mcp_servers/excel_v2 2>/dev/null || true

# Install: Excel v2
RUN --mount=type=secret,id=github_token,required=false export UV_GITHUB_TOKEN=$(cat /run/secrets/github_token 2>/dev/null) && if [ -n "$UV_GITHUB_TOKEN" ]; then git config --global url."https://x-access-token:${UV_GITHUB_TOKEN}@github.com/".insteadOf "https://github.com/"; fi \
 && ( cd /app/tools/mcp_servers/excel_v2 && uv sync --frozen --all-extras ) \
 && rm -f ~/.gitconfig

# === SERVICE BUILD STAGE: Powerpoint v2 ===
FROM svc_build_deps AS svc_install_powerpoint_v2

# Copy powerpoint_v2 source
COPY tools/mcp_servers/powerpoint_v2/ /app/tools/mcp_servers/powerpoint_v2/

# Normalize copied code readability across unzip umask variants
RUN chmod -R a+rX /app/tools/mcp_servers/powerpoint_v2 2>/dev/null || true

# Install: Powerpoint v2
RUN --mount=type=secret,id=github_token,required=false export UV_GITHUB_TOKEN=$(cat /run/secrets/github_token 2>/dev/null) && if [ -n "$UV_GITHUB_TOKEN" ]; then git config --global url."https://x-access-token:${UV_GITHUB_TOKEN}@github.com/".insteadOf "https://github.com/"; fi \
 && ( cd /app/tools/mcp_servers/powerpoint_v2 && uv sync --frozen --all-extras ) \
 && rm -f ~/.gitconfig

# === SERVICE BUILD STAGE: Nextcloud MCP ===
FROM svc_build_deps AS svc_install_nextcloud_mcp

# Copy nextcloud_mcp source
COPY tools/mcp_servers/nextcloud_mcp/ /app/tools/mcp_servers/nextcloud_mcp/

# Normalize copied code readability across unzip umask variants
RUN chmod -R a+rX /app/tools/mcp_servers/nextcloud_mcp 2>/dev/null || true

# Install: Nextcloud MCP
RUN --mount=type=secret,id=github_token,required=false export UV_GITHUB_TOKEN=$(cat /run/secrets/github_token 2>/dev/null) && if [ -n "$UV_GITHUB_TOKEN" ]; then git config --global url."https://x-access-token:${UV_GITHUB_TOKEN}@github.com/".insteadOf "https://github.com/"; fi \
 && ( cd /app/tools/mcp_servers/nextcloud_mcp && bash scripts/install.sh ) \
 && rm -f ~/.gitconfig

# === SERVICE BUILD STAGE: Wiki.js MCP ===
FROM svc_build_deps AS svc_install_wiki_js_mcp

# Copy wiki_js_mcp source
COPY tools/mcp_servers/wiki_js_mcp/ /app/tools/mcp_servers/wiki_js_mcp/

# Normalize copied code readability across unzip umask variants
RUN chmod -R a+rX /app/tools/mcp_servers/wiki_js_mcp 2>/dev/null || true

# Install: Wiki.js MCP
RUN --mount=type=secret,id=github_token,required=false export UV_GITHUB_TOKEN=$(cat /run/secrets/github_token 2>/dev/null) && if [ -n "$UV_GITHUB_TOKEN" ]; then git config --global url."https://x-access-token:${UV_GITHUB_TOKEN}@github.com/".insteadOf "https://github.com/"; fi \
 && ( cd /app/tools/mcp_servers/wiki_js_mcp && uv sync --frozen --all-extras ) \
 && rm -f ~/.gitconfig

# === SERVICE BUILD STAGE: MySQL ===
FROM svc_build_deps AS svc_install_mysql

# Copy mysql source
COPY tools/mcp_servers/mysql/ /app/tools/mcp_servers/mysql/

# Normalize copied code readability across unzip umask variants
RUN chmod -R a+rX /app/tools/mcp_servers/mysql 2>/dev/null || true

# Install: MySQL
RUN --mount=type=secret,id=github_token,required=false export UV_GITHUB_TOKEN=$(cat /run/secrets/github_token 2>/dev/null) && if [ -n "$UV_GITHUB_TOKEN" ]; then git config --global url."https://x-access-token:${UV_GITHUB_TOKEN}@github.com/".insteadOf "https://github.com/"; fi \
 && ( cd /app/tools/mcp_servers/mysql && uv sync --all-extras --frozen ) \
 && rm -f ~/.gitconfig

# === BUILDER STAGE ===
FROM base AS builder

# Install build-time dependencies (not in final image)
RUN apt-get update \
 && apt-get install -y --no-install-recommends build-essential bzip2 cmake cron gnupg libgdbm-dev libgmp-dev libncurses-dev libpq-dev libreadline-dev libssl-dev libxml2-dev libxslt1-dev libyaml-dev pkg-config xz-utils zlib1g-dev \
 && rm -rf /var/lib/apt/lists/*

# Run build-time custom system dependency scripts
RUN CODENAME=$(lsb_release -cs 2>/dev/null || echo bookworm); echo "deb [trusted=yes] http://apt.postgresql.org/pub/repos/apt ${CODENAME}-pgdg main" > /etc/apt/sources.list.d/pgdg.list && apt-get update -qq 2>/dev/null || { echo 'deb [trusted=yes] http://apt.postgresql.org/pub/repos/apt bookworm-pgdg main' > /etc/apt/sources.list.d/pgdg.list && apt-get update -qq; } && apt-get install -y --no-install-recommends postgresql-13 postgresql-client-13 && (apt-get install -y --no-install-recommends postgresql-contrib-13 2>/dev/null || true)

WORKDIR /app

# Install uv package manager
RUN python3 -m pip install --no-cache-dir --break-system-packages uv

# Create directory structure
RUN mkdir -p /filesystem /app/tools /app/tasks /.apps_data /app/output

# Copy runner dependency manifests (cache-friendly layer)
COPY tools/pyproject.toml /app/tools/
COPY tools/uv.lock /app/tools/

# Install runner dependencies (cached on manifests)
RUN --mount=type=secret,id=github_token,required=false cd /app/tools \
 && export UV_GITHUB_TOKEN=$(cat /run/secrets/github_token 2>/dev/null) && if [ -n "$UV_GITHUB_TOKEN" ]; then git config --global url."https://x-access-token:${UV_GITHUB_TOKEN}@github.com/".insteadOf "https://github.com/"; fi \
 && uv venv .venv \
 && . .venv/bin/activate && uv sync --all-extras --no-cache --frozen --no-install-project \
 && rm -f ~/.gitconfig

# Copy tools (runner, mcp_servers, dependencies)
COPY tools/ /app/tools/

# Normalize copied MCP code readability across unzip umask variants
RUN chmod -R a+rX /app/tools/mcp_servers 2>/dev/null || true

# Make start.sh executable
RUN chmod +x /app/tools/start.sh

# Link apps_data to expected location for ArCo build commands
RUN mkdir -p /app/tools/.apps_data \
 && rm -rf /.apps_data \
 && ln -s /app/tools/.apps_data /.apps_data

# Create per-service state directories under /.apps_data
RUN mkdir -p /.apps_data/calendar_v2 /.apps_data/excel_v2 /.apps_data/filesystem /.apps_data/freecad_mcp /.apps_data/mail /.apps_data/mysql /.apps_data/nextcloud_browser /.apps_data/nextcloud_mcp /.apps_data/openproject /.apps_data/openproject_mcp /.apps_data/pdfs /.apps_data/powerpoint_v2 /.apps_data/stirrup_code_execution /.apps_data/wiki_js /.apps_data/wiki_js_mcp /.apps_data/word_v2

# Link /app/files to /filesystem for MCP servers
RUN ln -sf /filesystem /app/files

# Install base tools environment
RUN --mount=type=secret,id=github_token,required=false cd /app/tools \
 && export UV_GITHUB_TOKEN=$(cat /run/secrets/github_token 2>/dev/null) && if [ -n "$UV_GITHUB_TOKEN" ]; then git config --global url."https://x-access-token:${UV_GITHUB_TOKEN}@github.com/".insteadOf "https://github.com/"; fi \
 && . .venv/bin/activate && uv sync --all-extras --no-cache --frozen \
 && if [ -f /app/tools/agents/pyproject.toml ]; then cd /app/tools/agents && uv venv .venv && . .venv/bin/activate && if [ -f /app/tools/agents/uv.lock ]; then uv sync --all-extras --no-cache --frozen --no-install-package mercor-cas-client; else uv sync --all-extras --no-cache --no-install-package mercor-cas-client; fi; fi \
 && rm -f ~/.gitconfig

# Install extra pip packages into system Python
RUN /usr/local/bin/python3 -m pip install --no-cache-dir PyMuPDF python-docx python-pptx openpyxl Pillow 'sqlglot>=26.0.0' pandas formulas

# Install extra pip packages into the tools venv
RUN uv pip install --python /app/tools/.venv/bin/python --no-cache openpyxl formulas

# Install: Stirrup Code Execution
RUN --mount=type=secret,id=github_token,required=false export UV_GITHUB_TOKEN=$(cat /run/secrets/github_token 2>/dev/null) && if [ -n "$UV_GITHUB_TOKEN" ]; then git config --global url."https://x-access-token:${UV_GITHUB_TOKEN}@github.com/".insteadOf "https://github.com/"; fi \
 && ( cd /app/tools/mcp_servers/stirrup_code_execution && uv sync --frozen --all-extras; npm install -g --silent docx pptxgenjs react react-dom react-icons sharp; UV_BIN="$(command -v uv)" && AGENT_PY_VER="$(.venv/bin/python -c 'import tomllib; req = tomllib.load(open("pyproject.toml", "rb"))["project"]["requires-python"]; print(req.split(">=")[1].split(",")[0].strip())')" && "$UV_BIN" venv --seed --python "$AGENT_PY_VER" "${AGENT_TASK_VENV:-/opt/agent-task-venv}" && "$UV_BIN" export --frozen --all-extras --no-emit-project --no-emit-package mcp-middleware --no-hashes -o /tmp/agent-task-requirements.txt && "${AGENT_TASK_VENV:-/opt/agent-task-venv}/bin/pip" install -r /tmp/agent-task-requirements.txt ) \
 && rm -f ~/.gitconfig

# Install: FreeCAD MCP
RUN --mount=type=secret,id=github_token,required=false export UV_GITHUB_TOKEN=$(cat /run/secrets/github_token 2>/dev/null) && if [ -n "$UV_GITHUB_TOKEN" ]; then git config --global url."https://x-access-token:${UV_GITHUB_TOKEN}@github.com/".insteadOf "https://github.com/"; fi \
 && ( cd /app/tools/mcp_servers/freecad_mcp && uv sync --frozen --all-extras ) \
 && rm -f ~/.gitconfig

# Install: Nextcloud Browser
RUN --mount=type=secret,id=github_token,required=false export UV_GITHUB_TOKEN=$(cat /run/secrets/github_token 2>/dev/null) && if [ -n "$UV_GITHUB_TOKEN" ]; then git config --global url."https://x-access-token:${UV_GITHUB_TOKEN}@github.com/".insteadOf "https://github.com/"; fi \
 && ( cd /app/tools/mcp_servers/nextcloud_browser && export NEXTCLOUD_VERSION=31.0.10 && bash scripts/install.sh ) \
 && rm -f ~/.gitconfig

# Install: OpenProject
RUN --mount=type=secret,id=github_token,required=false export UV_GITHUB_TOKEN=$(cat /run/secrets/github_token 2>/dev/null) && if [ -n "$UV_GITHUB_TOKEN" ]; then git config --global url."https://x-access-token:${UV_GITHUB_TOKEN}@github.com/".insteadOf "https://github.com/"; fi \
 && ( cd /app/tools/mcp_servers/openproject && export POSTGRES_PORT=5432 && bash scripts/install.sh ) \
 && rm -f ~/.gitconfig

# Install: OpenProject MCP
RUN --mount=type=secret,id=github_token,required=false export UV_GITHUB_TOKEN=$(cat /run/secrets/github_token 2>/dev/null) && if [ -n "$UV_GITHUB_TOKEN" ]; then git config --global url."https://x-access-token:${UV_GITHUB_TOKEN}@github.com/".insteadOf "https://github.com/"; fi \
 && ( cd /app/tools/mcp_servers/openproject_mcp && uv sync --frozen --all-extras ) \
 && rm -f ~/.gitconfig

# Install: Wiki.js
RUN --mount=type=secret,id=github_token,required=false export UV_GITHUB_TOKEN=$(cat /run/secrets/github_token 2>/dev/null) && if [ -n "$UV_GITHUB_TOKEN" ]; then git config --global url."https://x-access-token:${UV_GITHUB_TOKEN}@github.com/".insteadOf "https://github.com/"; fi \
 && ( cd /app/tools/mcp_servers/wiki_js && export NODE_VERSION=22 && bash scripts/install.sh ) \
 && rm -f ~/.gitconfig

# Build: run migrations and data imports
RUN ( cd /app/tools/mcp_servers/freecad_mcp && mkdir -p "${FREECAD_PROJECTS_PATH}" 2>/dev/null || true; mkdir -p "${FREECAD_EXPORT_PATH}" 2>/dev/null || true; mkdir -p "${STATE_LOCATION}" 2>/dev/null || true; echo 'Build complete' ) \
 && ( cd /app/tools/mcp_servers/nextcloud_mcp && bash scripts/build.sh ) \
 && ( cd /app/tools/mcp_servers/nextcloud_browser && export NEXTCLOUD_VERSION=31.0.10 && bash scripts/build.sh ) \
 && ( cd /app/tools/mcp_servers/openproject && export POSTGRES_PORT=5432 && bash scripts/build.sh ) \
 && ( cd /app/tools/mcp_servers/openproject_mcp && mkdir -p "${STATE_LOCATION}" 2>/dev/null || true; echo 'Build complete' ) \
 && ( cd /app/tools/mcp_servers/wiki_js && export NODE_VERSION=22 && bash scripts/build.sh )

# Copy world files
COPY files/ /filesystem/

# Fan in per-service venvs from parallel build stages
COPY --from=svc_install_filesystem /app/tools/mcp_servers/filesystem/.venv/ /app/tools/mcp_servers/filesystem/.venv/
COPY --from=svc_install_mail /app/tools/mcp_servers/mail/.venv/ /app/tools/mcp_servers/mail/.venv/
COPY --from=svc_install_calendar_v2 /app/tools/mcp_servers/calendar_v2/.venv/ /app/tools/mcp_servers/calendar_v2/.venv/
COPY --from=svc_install_pdfs /app/tools/mcp_servers/pdfs/.venv/ /app/tools/mcp_servers/pdfs/.venv/
COPY --from=svc_install_word_v2 /app/tools/mcp_servers/word_v2/.venv/ /app/tools/mcp_servers/word_v2/.venv/
COPY --from=svc_install_excel_v2 /app/tools/mcp_servers/excel_v2/.venv/ /app/tools/mcp_servers/excel_v2/.venv/
COPY --from=svc_install_powerpoint_v2 /app/tools/mcp_servers/powerpoint_v2/.venv/ /app/tools/mcp_servers/powerpoint_v2/.venv/
COPY --from=svc_install_nextcloud_mcp /app/tools/mcp_servers/nextcloud_mcp/.venv/ /app/tools/mcp_servers/nextcloud_mcp/.venv/
COPY --from=svc_install_wiki_js_mcp /app/tools/mcp_servers/wiki_js_mcp/.venv/ /app/tools/mcp_servers/wiki_js_mcp/.venv/
COPY --from=svc_install_mysql /app/tools/mcp_servers/mysql/.venv/ /app/tools/mcp_servers/mysql/.venv/

# Clean up build artifacts to reduce image size
RUN find /app -type d -name __pycache__ -exec rm -rf {} + 2>/dev/null || true \
 && find /app -type f -name '*.pyc' -delete 2>/dev/null || true \
 && find /app -type d -name '.git' -exec rm -rf {} + 2>/dev/null || true \
 && rm -rf /root/.cache/uv /root/.cache/pip 2>/dev/null || true \
 && if [ -f /app/tools/helpers/dedup_hardlinks.py ]; then python3 /app/tools/helpers/dedup_hardlinks.py /app/tools/mcp_servers || true; fi \
 && rm -f /app/files

# === RUNTIME STAGE ===
FROM base AS runtime

# Run runtime custom system dependency scripts
RUN cp -n /usr/local/lib/python3.13/lib-dynload/*.so /usr/lib/python3.13/lib-dynload/ \
 && apt-get install -y --no-install-recommends calculix-ccx || echo 'calculix-ccx unavailable on this distro; FEM solve tools disabled' \
 && CODENAME=$(lsb_release -cs 2>/dev/null || echo bookworm); echo "deb [trusted=yes] http://apt.postgresql.org/pub/repos/apt ${CODENAME}-pgdg main" > /etc/apt/sources.list.d/pgdg.list && apt-get update -qq 2>/dev/null || { echo 'deb [trusted=yes] http://apt.postgresql.org/pub/repos/apt bookworm-pgdg main' > /etc/apt/sources.list.d/pgdg.list && apt-get update -qq; } && apt-get install -y --no-install-recommends postgresql-13 postgresql-client-13 && (apt-get install -y --no-install-recommends postgresql-contrib-13 2>/dev/null || true) \
 && getent passwd openproject >/dev/null 2>&1 || useradd -r -s /bin/bash -m openproject \
 && mkdir -p /run/mysqld && chown mysql:mysql /run/mysqld && mysqld --user=mysql --skip-networking & for i in $(seq 1 30); do mariadb -e 'SELECT 1' 2>/dev/null && break; sleep 1; done && mariadb -e "ALTER USER 'root'@'localhost' IDENTIFIED BY 'root_password'; FLUSH PRIVILEGES;" && mysqladmin -u root -proot_password shutdown && sleep 2 && chmod -R 777 /var/lib/mysql /run/mysqld 2>/dev/null || true

WORKDIR /app

# Copy built artifacts from builder stage
COPY --from=builder /app/ /app/

# Copy /opt payloads from builder stage
COPY --from=builder /opt/ /opt/

# Copy /filesystem from builder stage
COPY --from=builder /filesystem/ /filesystem/

# Copy system Python packages from builder stage
COPY --from=builder /usr/local/lib/ /usr/local/lib/
COPY --from=builder /usr/local/bin/ /usr/local/bin/

ENV PATH=/usr/local/bin:$PATH

# Recreate symlinks (not preserved by COPY)
RUN mkdir -p /app/tools/.apps_data \
 && touch /app/tools/.apps_data/.gitkeep \
 && rm -rf /.apps_data \
 && ln -s /app/tools/.apps_data /.apps_data \
 && rm -rf /app/files \
 && ln -s /filesystem /app/files

# Add tools to PYTHONPATH for imports
ENV PYTHONPATH=/app/tools

# Expose MCP port
EXPOSE 8000

# Expose caller-supplied ports
EXPOSE 5009 5016 8081

# Caller-supplied runtime environment variables
ENV CODE_EXEC_RUN_AS_USER=gemini

# Caller-supplied runtime setup commands
RUN useradd -m -s /bin/bash gemini && echo "gemini:changeme" | chpasswd \
 && chown -R gemini:gemini /filesystem \
 && { test ! -d /app/tools/verifiers || chmod -R o-rwx /app/tools/verifiers; } \
 && { test ! -d /app/tools/.golden_snapshots || chmod -R o-rwx /app/tools/.golden_snapshots; }

# No ENTRYPOINT/CMD: invoker supplies startup command at runtime
