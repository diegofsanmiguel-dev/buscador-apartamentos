# Buscador de apartamentos, norte de Bogotá

Busca cada 2 días apartamentos en venta en Bella Suiza, Recodo del Country, La Carolina, La Calleja y Lisboa (3+ alcobas, más de 110 m², hasta $1.050 millones) en Fincaraíz, Metrocuadrado, Ciencuadras y Engel & Völkers. Agrupa los avisos repetidos entre portales y publica un tablero web que se abre en el Mac o el iPhone.

## Cómo funciona

- `buscador/buscar.py`: el buscador (Python, sin librerías externas). Guarda el histórico en `data/listings.json`, de modo que sabe qué es nuevo y qué bajó de precio.
- `.github/workflows/buscar.yml`: GitHub Actions lo corre cada 2 días a las 7:41 AM (hora Bogotá), guarda el resultado y publica la página con GitHub Pages. Si hay apartamentos nuevos, crea un *issue* y te llega la notificación de GitHub.
- `site/`: la página web. Los estados (por contactar, visitar, descartado) y los comentarios se guardan en Supabase y solo los ven los correos de la tabla `miembros`.

## Puesta en marcha (una sola vez)

1. **Supabase**: en *SQL Editor* pega `supabase.sql`, cambia los dos correos del final y dale *Run*. En *Authentication → URL Configuration*, pon la dirección de la página (por ejemplo `https://TU_USUARIO.github.io/buscador-apartamentos/`) en *Site URL* y en *Redirect URLs*.
2. **config.js**: pon la *Project URL* y la clave *anon public* de Supabase en `site/config.js`.
3. **GitHub Pages**: en el repositorio ve a *Settings → Pages → Build and deployment → Source* y elige **GitHub Actions**.
4. **Primera corrida**: en *Actions → Buscar apartamentos → Run workflow*.

## En el iPhone

Abre la página en Safari → botón Compartir → **Agregar a pantalla de inicio**. Queda como una app. Entra con tu correo (te llega un enlace) para marcar estados y comentar.

## Cambiar criterios

Al inicio de `buscador/buscar.py`: `PRECIO_MAX`, `AREA_MIN`, `MIN_HAB`, `BARRIOS_Q`.
