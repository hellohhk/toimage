FROM node:22-alpine AS build

WORKDIR /app

ARG VITE_API_BASE_URL=https://api.yourdomain.com/v1
ENV VITE_API_BASE_URL=${VITE_API_BASE_URL}

COPY package*.json ./
RUN npm ci --include=optional \
    && npm install --no-save --include=optional @rolldown/binding-linux-x64-musl@1.0.3

COPY . .
RUN npm run build

FROM nginx:1.27-alpine AS runtime

COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/dist /usr/share/nginx/html

EXPOSE 80

CMD ["nginx", "-g", "daemon off;"]
