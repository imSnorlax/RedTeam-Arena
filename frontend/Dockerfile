FROM node:22-alpine
WORKDIR /app
COPY package.json ./
RUN npm install --no-audit --no-fund
COPY index.html vite.config.ts tsconfig.json ./
COPY src ./src
ENV BACKEND_URL=http://backend:8000
EXPOSE 5173
CMD ["npm","run","dev","--","--host","0.0.0.0","--strictPort"]
