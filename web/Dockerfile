# The page. npm runs only in here, never on the computer itself.
#   test     lint, type check, tests, build and size:   docker compose run --rm web-test
#   preview  the finished page on this computer:        docker compose up
#   files    only the finished files, for GitHub Pages

FROM node:26.15.1-trixie-slim AS base
WORKDIR /web
COPY package.json package-lock.json .npmrc ./
# Installs exactly what the lock file names, and compares every package with its hash.
RUN npm ci
COPY . .
# The address of the service is built into the page.
ARG VITE_SERVICE=https://seat-rush.onrender.com
ENV VITE_SERVICE=$VITE_SERVICE


FROM base AS test
CMD ["npm", "run", "check"]


# If the page is too big, there are no files.
FROM base AS build
RUN npm run build && npm run size


FROM build AS preview
USER node
CMD ["npx", "vite", "preview", "--configLoader", "native", "--host", "0.0.0.0", "--port", "8020", "--strictPort"]


FROM scratch AS files
COPY --from=build /web/dist /
