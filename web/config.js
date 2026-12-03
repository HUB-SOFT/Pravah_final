/* ==========================================================================
   Deployment configuration.
   Leave PRAVAH_API_BASE empty when the API is served from the same origin
   (a single-service deploy: Render, Railway, Koyeb, or localhost).

   When the interface is hosted separately — for example the static frontend on
   Vercel and the API on Render — set the full API origin here, without a
   trailing slash:

       window.PRAVAH_API_BASE = 'https://pravah-api.onrender.com';

   The value is read once at load time by api.js.
   ========================================================================== */
window.PRAVAH_API_BASE = '';
