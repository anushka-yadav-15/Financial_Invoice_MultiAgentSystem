#!/bin/bash
# Google Cloud Run Deployment Script for Financial MAS (3 Services)
# As specified in PRD Section 9.2 & FR-42

PROJECT_ID=${1:-"financial-mas-prod"}
REGION=${2:-"us-central1"}
REPOSITORY=${3:-"financial-mas-repo"}

echo "Deploying Financial Invoice Reconciliation MAS to Cloud Run..."
gcloud services enable run.googleapis.com artifactregistry.googleapis.com secretmanager.googleapis.com --project "$PROJECT_ID"

BASE_URL="$REGION-docker.pkg.dev/$PROJECT_ID/$REPOSITORY"

# 1. Build & Push
docker build -t "$BASE_URL/case-service:latest" -f Dockerfile.case_service ..
docker push "$BASE_URL/case-service:latest"

docker build -t "$BASE_URL/verification-service:latest" -f Dockerfile.verification_service ..
docker push "$BASE_URL/verification-service:latest"

docker build -t "$BASE_URL/tool-service:latest" -f Dockerfile.tool_service ..
docker push "$BASE_URL/tool-service:latest"

# 2. Deploy Tool Service
gcloud run deploy mas-tool-service \
  --image "$BASE_URL/tool-service:latest" \
  --region "$REGION" --platform managed --allow-unauthenticated --port 8002 --project "$PROJECT_ID"

TOOL_URL=$(gcloud run services describe mas-tool-service --region "$REGION" --format 'value(status.url)' --project "$PROJECT_ID")

# 3. Deploy Verification Service
gcloud run deploy mas-verification-service \
  --image "$BASE_URL/verification-service:latest" \
  --region "$REGION" --platform managed --allow-unauthenticated --port 8001 --project "$PROJECT_ID"

VERIFY_URL=$(gcloud run services describe mas-verification-service --region "$REGION" --format 'value(status.url)' --project "$PROJECT_ID")

# 4. Deploy Case Service
gcloud run deploy mas-case-service \
  --image "$BASE_URL/case-service:latest" \
  --region "$REGION" --platform managed --allow-unauthenticated --port 8501 \
  --set-env-vars "A2A_VERIFICATION_URL=$VERIFY_URL,MCP_TOOL_SERVICE_URL=$TOOL_URL" \
  --project "$PROJECT_ID"

echo "Deployment completed successfully."

