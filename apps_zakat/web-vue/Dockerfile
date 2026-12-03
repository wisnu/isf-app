FROM node:20-alpine AS builder
WORKDIR /app
ARG VITE_API_BASE_URL=https://isf-zakat.ekyqmp.easypanel.host
ARG VITE_PORTAL_DOMAIN=zakat
ARG VITE_BFF_PORT=7000
ENV VITE_API_BASE_URL=$VITE_API_BASE_URL
ENV VITE_PORTAL_DOMAIN=$VITE_PORTAL_DOMAIN
ENV VITE_BFF_PORT=$VITE_BFF_PORT
COPY package.json package-lock.json ./
RUN npm ci
COPY . .
RUN npx vite build

FROM nginx:alpine
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=builder /app/dist /usr/share/nginx/html
EXPOSE 80
CMD ["nginx", "-g", "daemon off;"]
