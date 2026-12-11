FROM node:22-alpine AS build
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci
COPY . .
RUN npm run build

FROM nginx:1.27-alpine
# The official image renders *.template files with envsubst at start-up (only variables that are set).
COPY nginx/default.conf.template /etc/nginx/templates/default.conf.template
ENV GATEWAY_HOSTPORT=gateway:8000
ENV NGINX_ENVSUBST_FILTER=GATEWAY_HOSTPORT
COPY --from=build /app/dist /usr/share/nginx/html
EXPOSE 80
HEALTHCHECK --interval=15s --timeout=3s CMD wget -qO- http://127.0.0.1/healthz || exit 1
