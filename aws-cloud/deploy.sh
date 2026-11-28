#!/usr/bin/env bash
# Deploy the Falco Wings demo. Needs AWS credentials in the environment (never commit them).
#   ./deploy.sh [stack-name] [region]
set -euo pipefail
STACK=${1:-falco-wings-demo}; REGION=${2:-eu-central-1}
cd "$(dirname "$0")"
ACCOUNT=$(aws sts get-caller-identity --query Account --output text)
ART="${STACK}-artifacts-${ACCOUNT}-${REGION}"
aws s3api head-bucket --bucket "$ART" 2>/dev/null || \
  aws s3api create-bucket --bucket "$ART" --region "$REGION" --create-bucket-configuration LocationConstraint="$REGION" >/dev/null
# Lambda package (+ websockets for the aisstream.io adapter)
B=$(mktemp -d)
mkdir -p $B/pkg
cp lambdas/*.py $B/pkg/
pip install -q --target $B/pkg --python-version 3.12 --platform manylinux2014_x86_64 --only-binary=:all: websockets==13.1 >/dev/null
(cd $B/pkg && zip -qr ../lambda.zip .)
KEY="lambda/$(sha1sum $B/lambda.zip | cut -c1-12).zip"
aws s3 cp $B/lambda.zip "s3://$ART/$KEY" --region "$REGION" >/dev/null
aws cloudformation deploy --region "$REGION" --stack-name "$STACK" --template-file template.yaml \
  --capabilities CAPABILITY_IAM --no-fail-on-empty-changeset \
  --parameter-overrides CodeS3Bucket="$ART" CodeS3Key="$KEY" ${GFW_TOKEN:+GfwToken=$GFW_TOKEN} ${AISSTREAM_KEY:+AisStreamKey=$AISSTREAM_KEY} ${INGEST_TOKEN:+IngestToken=$INGEST_TOKEN}
out() { aws cloudformation describe-stacks --region "$REGION" --stack-name "$STACK" --query "Stacks[0].Outputs[?OutputKey=='$1'].OutputValue" --output text; }
BUCKET=$(out SiteBucketName); DIST=$(out DistributionId)
aws s3 sync site "s3://$BUCKET" --delete --region "$REGION" --exclude "*.webp" --cache-control "max-age=60" >/dev/null
aws s3 sync site "s3://$BUCKET" --region "$REGION" --exclude "*" --include "*.webp" --cache-control "max-age=86400" >/dev/null
aws cloudfront create-invalidation --distribution-id "$DIST" --paths "/*" >/dev/null
echo "Site: $(out SiteUrl)"
