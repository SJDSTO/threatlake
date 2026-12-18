#!/bin/sh
# Startet SeaweedFS mit S3-Schnittstelle. Die Zugangsdaten kommen aus der Umgebung (.env),
# nicht aus einer eingecheckten Datei.
set -eu
: "${S3_ACCESS_KEY:?S3_ACCESS_KEY fehlt}"
: "${S3_SECRET_KEY:?S3_SECRET_KEY fehlt}"
printf '{"identities":[{"name":"threatlake","credentials":[{"accessKey":"%s","secretKey":"%s"}],"actions":["Admin","Read","Write","List","Tagging"]}]}\n' \
  "$S3_ACCESS_KEY" "$S3_SECRET_KEY" > /tmp/s3.json
exec weed server -dir=/data -ip.bind=0.0.0.0 -s3 -s3.port=8333 -s3.config=/tmp/s3.json
