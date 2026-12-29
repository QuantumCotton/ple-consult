# === IDENTITY BASE STAGE (shared by builder + runtime) ===
FROM python:3.13-slim-trixie AS base

# Install runtime dependencies — creates all system accounts
RUN apt-get update \
 && apt-get install -y --no-install-recommends 7zip acl ca-certificates curl file fonts-liberation freecad gmsh libarpack2t64 libgfortran5 libreoffice-calc libreoffice-core libreoffice-impress libreoffice-writer openmpi-bin poppler-utils proot python-is-python3 python3-pip qpdf socat tesseract-ocr tesseract-ocr-eng unzip util-linux zip \
 && rm -rf /var/lib/apt/lists/*

# === PARALLEL SERVICE BUILD BASE (uv + build deps) [svc_build_deps] ===
FROM base AS svc_build_deps

# Install build-time dependencies
RUN apt-get update \
 && apt-get install -y --no-install-recommends build-essential gcc git libc6-dev xz-utils \
 && rm -rf /var/lib/apt/lists/*

# Install uv package manager
RUN python3 -m pip install --no-cache-dir --break-system-packages uv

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

# === BUILDER STAGE ===
FROM base AS builder

# Install build-time dependencies (not in final image)
RUN apt-get update \
 && apt-get install -y --no-install-recommends build-essential gcc git libc6-dev xz-utils \
 && rm -rf /var/lib/apt/lists/*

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
RUN mkdir -p /.apps_data/calendar_v2 /.apps_data/code_execution /.apps_data/excel_v2 /.apps_data/filesystem /.apps_data/freecad_mcp /.apps_data/mail /.apps_data/pdfs /.apps_data/powerpoint_v2 /.apps_data/word_v2

# Link /app/files to /filesystem for MCP servers
RUN ln -sf /filesystem /app/files

# Install base tools environment
RUN --mount=type=secret,id=github_token,required=false cd /app/tools \
 && export UV_GITHUB_TOKEN=$(cat /run/secrets/github_token 2>/dev/null) && if [ -n "$UV_GITHUB_TOKEN" ]; then git config --global url."https://x-access-token:${UV_GITHUB_TOKEN}@github.com/".insteadOf "https://github.com/"; fi \
 && . .venv/bin/activate && uv sync --all-extras --no-cache --frozen \
 && if [ -f /app/tools/agents/pyproject.toml ]; then cd /app/tools/agents && uv venv .venv && . .venv/bin/activate && if [ -f /app/tools/agents/uv.lock ]; then uv sync --all-extras --no-cache --frozen --no-install-package mercor-cas-client; else uv sync --all-extras --no-cache --no-install-package mercor-cas-client; fi; fi \
 && rm -f ~/.gitconfig

# Install extra pip packages into system Python
RUN /usr/local/bin/python3 -m pip install --no-cache-dir PyMuPDF python-docx python-pptx pypdf openpyxl Pillow 'sqlglot>=26.0.0' pandas formulas

# Install extra pip packages into the tools venv
RUN uv pip install --python /app/tools/.venv/bin/python --no-cache openpyxl formulas

# Install: Code Execution
RUN --mount=type=secret,id=github_token,required=false export UV_GITHUB_TOKEN=$(cat /run/secrets/github_token 2>/dev/null) && if [ -n "$UV_GITHUB_TOKEN" ]; then git config --global url."https://x-access-token:${UV_GITHUB_TOKEN}@github.com/".insteadOf "https://github.com/"; fi \
 && ( cd /app/tools/mcp_servers/code_execution && export CODE_EXEC_PACKAGE_PROFILE='' INSTALL_MEDICINE=false INSTALL_SCICOMP=false && set -e; apt-get update -qq && apt-get install -y -qq gcc libc6-dev poppler-utils python3-pip python-is-python3; mkdir -p /app/lib; gcc -shared -fPIC -O2 -o /app/lib/sandbox_fs.so mcp_servers/code_execution_server/sandbox_fs.c -ldl -lpthread; chmod 755 /app/lib/sandbox_fs.so; rm -f /usr/lib/python3*/EXTERNALLY-MANAGED; ln -sf /usr/bin/pip3 /usr/local/bin/pip; EXTRA_GROUPS=""; if [ "$INSTALL_MEDICINE" = "true" ]; then EXTRA_GROUPS="$EXTRA_GROUPS --group medicine"; fi; if [ "$INSTALL_SCICOMP" = "true" ]; then EXTRA_GROUPS="$EXTRA_GROUPS --group scicomp"; fi; uv sync --frozen --all-extras$EXTRA_GROUPS; uv export --frozen --no-dev --no-hashes$EXTRA_GROUPS > /tmp/requirements.txt; grep -v '^-e ' /tmp/requirements.txt | grep -v '^\./' | grep -v '^mercor-rls-code-execution' | grep -v '^Resolved ' | grep -v '^pip=' > /tmp/requirements_filtered.txt; SYSTEM_PYTHON=/usr/bin/python3; if [ -x /usr/local/bin/python3 ]; then SYSTEM_PYTHON=/usr/local/bin/python3; fi; CODE_EXEC_MIRROR=/usr/local/lib/code_execution; "$SYSTEM_PYTHON" -m pip install --no-deps --target "$CODE_EXEC_MIRROR" -q -r /tmp/requirements_filtered.txt || exit 1; rm /tmp/requirements.txt /tmp/requirements_filtered.txt; install -d "$CODE_EXEC_MIRROR/bin"; install -m 0755 mcp_servers/code_execution_server/sandbox_bin/soffice "$CODE_EXEC_MIRROR/bin/soffice"; ln -sf soffice "$CODE_EXEC_MIRROR/bin/libreoffice"; if [ -n "$CODE_EXEC_PACKAGE_PROFILE" ]; then case "$CODE_EXEC_PACKAGE_PROFILE" in *[!a-z0-9_]*) echo "invalid CODE_EXEC_PACKAGE_PROFILE" >&2; exit 1;; esac; PROFILE_FILE="profiles/$CODE_EXEC_PACKAGE_PROFILE.txt"; [ -f "$PROFILE_FILE" ] || { echo "unknown profile: $PROFILE_FILE" >&2; exit 1; }; PROFILE_DIR="$CODE_EXEC_MIRROR/profile"; rm -rf "$PROFILE_DIR"; "$SYSTEM_PYTHON" -m venv --without-pip "$PROFILE_DIR/venv" || exit 1; uv pip install --python "$PROFILE_DIR/venv/bin/python" --no-deps --no-cache -q -r "$PROFILE_FILE" || exit 1; install -m 0644 mcp_servers/code_execution_server/run_python.py "$PROFILE_DIR/run_python.py"; "$PROFILE_DIR/venv/bin/python" -I scripts/write_profile_manifest.py "$CODE_EXEC_PACKAGE_PROFILE" "$PROFILE_FILE" "$PROFILE_DIR/run_python.py" "$PROFILE_DIR/MANIFEST.json" || exit 1; chmod -R a+rX "$PROFILE_DIR"; fi ) \
 && rm -f ~/.gitconfig

# Install: FreeCAD MCP
RUN --mount=type=secret,id=github_token,required=false export UV_GITHUB_TOKEN=$(cat /run/secrets/github_token 2>/dev/null) && if [ -n "$UV_GITHUB_TOKEN" ]; then git config --global url."https://x-access-token:${UV_GITHUB_TOKEN}@github.com/".insteadOf "https://github.com/"; fi \
 && ( cd /app/tools/mcp_servers/freecad_mcp && uv sync --frozen --all-extras ) \
 && rm -f ~/.gitconfig

# Build: run migrations and data imports
RUN ( cd /app/tools/mcp_servers/freecad_mcp && mkdir -p "${FREECAD_PROJECTS_PATH}" 2>/dev/null || true; mkdir -p "${FREECAD_EXPORT_PATH}" 2>/dev/null || true; mkdir -p "${STATE_LOCATION}" 2>/dev/null || true; echo 'Build complete' )

# Copy world files
COPY files/ /filesystem/

# Fan in per-service venvs from parallel build stages
COPY --from=svc_install_mail /app/tools/mcp_servers/mail/.venv/ /app/tools/mcp_servers/mail/.venv/
COPY --from=svc_install_powerpoint_v2 /app/tools/mcp_servers/powerpoint_v2/.venv/ /app/tools/mcp_servers/powerpoint_v2/.venv/
COPY --from=svc_install_filesystem /app/tools/mcp_servers/filesystem/.venv/ /app/tools/mcp_servers/filesystem/.venv/
COPY --from=svc_install_pdfs /app/tools/mcp_servers/pdfs/.venv/ /app/tools/mcp_servers/pdfs/.venv/
COPY --from=svc_install_calendar_v2 /app/tools/mcp_servers/calendar_v2/.venv/ /app/tools/mcp_servers/calendar_v2/.venv/
COPY --from=svc_install_word_v2 /app/tools/mcp_servers/word_v2/.venv/ /app/tools/mcp_servers/word_v2/.venv/
COPY --from=svc_install_excel_v2 /app/tools/mcp_servers/excel_v2/.venv/ /app/tools/mcp_servers/excel_v2/.venv/

# Clean up build artifacts to reduce image size
RUN find /app -type d -name __pycache__ -exec rm -rf {} + 2>/dev/null || true \
 && find /app -type f -name '*.pyc' -delete 2>/dev/null || true \
 && find /app -type d -name '.git' -exec rm -rf {} + 2>/dev/null || true \
 && rm -rf /root/.cache/uv /root/.cache/pip 2>/dev/null || true \
 && if [ -f /app/tools/helpers/dedup_hardlinks.py ]; then python3 /app/tools/helpers/dedup_hardlinks.py /app/tools/mcp_servers || true; fi \
 && rm -f /app/files

# Guarantee the /var/www copy source exists
RUN mkdir -p /var/www

# === RUNTIME STAGE ===
FROM base AS runtime

# Run runtime custom system dependency scripts
RUN cp -n /usr/local/lib/python3.13/lib-dynload/*.so /usr/lib/python3.13/lib-dynload/ \
 && ( set -eu; apt-get install -y --no-install-recommends calculix-ccx && exit 0; a="$(dpkg --print-architecture)"; case "$a" in amd64) cs=a448239f3caf5a324f9589a636e595e3e676153489f75843e509decb6809f346 ss=51faa6a5aad9aba20beadffba5d4d9e28fa7a5ef426a1d4fa16c825fd80034a0;; arm64) cs=4aa9be426558b36206ba402b3c4b1bee713d9b1f7a60c01cd0907d535a143af8 ss=083e42980afb2170ba51df6463acf2330dfd5104f904f5d3bf8f14eedb0f36f0;; *) exit 1;; esac; t="$(mktemp -d)" || exit 1; trap 'rm -rf "$t"' EXIT; g() { curl -fsSL -o "$1" "https://snapshot.debian.org/archive/debian/20240101T023759Z/pool/main/$2" || curl -fsSL -o "$1" "https://deb.debian.org/debian/pool/main/$2"; echo "$3  $1" | sha256sum -c -; }; g "$t/ccx.deb" "c/calculix-ccx/calculix-ccx_2.20-1_$a.deb" "$cs" || exit 1; g "$t/spooles.deb" "s/spooles/libspooles2.2_2.2-14_$a.deb" "$ss" || exit 1; dpkg-deb -x "$t/ccx.deb" "$t/x" || exit 1; dpkg-deb -x "$t/spooles.deb" "$t/x" || exit 1; cp -a "$t"/x/usr/lib/*/libspooles.so* /usr/local/lib/ || exit 1; ldconfig; if ldd "$t/x/usr/bin/ccx" | grep "not found"; then rm -f /usr/local/lib/libspooles.so*; ldconfig; exit 1; fi; install -m 0755 "$t/x/usr/bin/ccx" /usr/local/bin/ccx || { rm -f /usr/local/lib/libspooles.so*; ldconfig; exit 1; }; ldconfig ) || echo 'calculix-ccx unavailable on this distro; FEM solve tools disabled'

WORKDIR /app

# Copy built artifacts from builder stage
COPY --from=builder /app/ /app/

# Copy /opt payloads from builder stage
COPY --from=builder /opt/ /opt/

# Copy /var/www web roots from builder stage
COPY --from=builder /var/www/ /var/www/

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

# Caller-supplied runtime environment variables
ENV CODE_EXEC_RUN_AS_USER=gemini

# Caller-supplied runtime setup commands
RUN useradd -m -s /bin/bash gemini && echo "gemini:changeme" | chpasswd \
 && chown -R gemini:gemini /filesystem \
 && { test ! -d /app/tools/verifiers || chmod -R o-rwx /app/tools/verifiers; } \
 && { test ! -d /app/tools/.golden_snapshots || chmod -R o-rwx /app/tools/.golden_snapshots; }

# No ENTRYPOINT/CMD: invoker supplies startup command at runtime
