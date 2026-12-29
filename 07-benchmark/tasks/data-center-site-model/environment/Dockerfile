# Python base with no evaluator requirements in the image; the world is staged at /app/files and /filesystem,
# and WORKDIR is the world root. environment/ is the build context.
FROM python:3.11-slim

COPY filesystem/ /app/files/
RUN ln -s /app/files /filesystem

WORKDIR /app/files/frontier__DCBim__p6_002
