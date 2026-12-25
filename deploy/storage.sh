#!/bin/sh
# Start the file storage with one account and access from the site only.
set -eu
umask 077
cat > /tmp/s3.json <<JSON
{"identities": [{"name": "site", "credentials": [{"accessKey": "$ACCESS_KEY", "secretKey": "$SECRET_KEY"}],
  "actions": ["Admin", "Read", "Write", "List"]}]}
JSON
exec weed server -dir=/data -ip.bind=0.0.0.0 -master.volumeSizeLimitMB=1024 -volume.max=0 \
    -s3 -s3.port=8333 -s3.config=/tmp/s3.json -s3.allowedOrigins="$SITE"
