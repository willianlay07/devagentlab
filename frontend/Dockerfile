# Stage 1: Build React application
FROM node:22-bookworm-slim AS builder

WORKDIR /app

# Match local npm version
RUN npm install -g npm@11.6.2

# Install dependencies
COPY package.json package-lock.json ./

RUN npm ci --no-audit --no-fund

# Vite build-time configuration
ARG VITE_API_BASE_URL=http://127.0.0.1:8000/api
ARG VITE_PREVIEW_ORIGIN=http://localhost:8002

ENV VITE_API_BASE_URL=${VITE_API_BASE_URL} \
    VITE_PREVIEW_ORIGIN=${VITE_PREVIEW_ORIGIN}

# Copy frontend source
COPY . .

# Build production application
RUN npm run build


# Stage 2: Production Nginx server
FROM nginx:stable-alpine

# Copy Nginx configuration
COPY nginx.conf /etc/nginx/conf.d/default.conf

# Copy compiled React application
COPY --from=builder /app/dist /usr/share/nginx/html

EXPOSE 80

CMD ["nginx", "-g", "daemon off;"]