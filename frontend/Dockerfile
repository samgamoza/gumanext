# GumaNext portal (admin console + customer portal + claim flow)
FROM node:22-alpine AS deps
RUN corepack enable
WORKDIR /app
COPY package.json pnpm-lock.yaml* ./
RUN pnpm install --frozen-lockfile

FROM node:22-alpine AS build
RUN corepack enable
WORKDIR /app
ARG NEXT_PUBLIC_API_URL=http://localhost:8000
# The public name and the domain claimed sites live on (src/lib/brand.ts). Baked in at build time, like the API URL.
ARG NEXT_PUBLIC_BRAND_NAME=GumaNext
ARG NEXT_PUBLIC_SITE_DOMAIN=gumanext.dev
ARG NEXT_PUBLIC_SUPPORT_CONTACT=
ARG NEXT_PUBLIC_CLAIM_REVIEW_TIME=
# Who stands behind the privacy notice and the terms (docs/LEGAL_PAGES.md). Empty = the pages say they are drafts.
ARG NEXT_PUBLIC_LEGAL_NAME=
ARG NEXT_PUBLIC_LEGAL_ADDRESS=
ARG NEXT_PUBLIC_LEGAL_REVIEWED_ON=
ENV NEXT_PUBLIC_API_URL=$NEXT_PUBLIC_API_URL NEXT_PUBLIC_BRAND_NAME=$NEXT_PUBLIC_BRAND_NAME \
    NEXT_PUBLIC_SITE_DOMAIN=$NEXT_PUBLIC_SITE_DOMAIN NEXT_PUBLIC_SUPPORT_CONTACT=$NEXT_PUBLIC_SUPPORT_CONTACT \
    NEXT_PUBLIC_CLAIM_REVIEW_TIME=$NEXT_PUBLIC_CLAIM_REVIEW_TIME NEXT_PUBLIC_LEGAL_NAME=$NEXT_PUBLIC_LEGAL_NAME \
    NEXT_PUBLIC_LEGAL_ADDRESS=$NEXT_PUBLIC_LEGAL_ADDRESS NEXT_PUBLIC_LEGAL_REVIEWED_ON=$NEXT_PUBLIC_LEGAL_REVIEWED_ON \
    NEXT_TELEMETRY_DISABLED=1
COPY --from=deps /app/node_modules ./node_modules
COPY . .
RUN pnpm build

FROM node:22-alpine AS runtime
ENV NODE_ENV=production NEXT_TELEMETRY_DISABLED=1 PORT=3000 HOSTNAME=0.0.0.0
WORKDIR /app
RUN addgroup -S -g 10001 gumanext && adduser -S -u 10001 -G gumanext gumanext
COPY --from=build --chown=gumanext:gumanext /app/.next/standalone ./
COPY --from=build --chown=gumanext:gumanext /app/.next/static ./.next/static
COPY --from=build --chown=gumanext:gumanext /app/public ./public
USER gumanext
EXPOSE 3000
CMD ["node", "server.js"]
