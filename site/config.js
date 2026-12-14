// Configuración de la página. La clave "anon" de Supabase es pública por diseño:
// la seguridad la dan las reglas (RLS) de supabase.sql, que solo dejan leer y escribir a los correos de la tabla "miembros".
window.APP_CONFIG = {
  supabaseUrl: "https://bfxojsksavjxauqqbujp.supabase.co",       // p. ej. https://xxxx.supabase.co
  supabaseAnonKey: "sb_publishable_ScBImOSDoTSbt7UJPThF2A_tKVMv38M"    // Project Settings → API → anon public
};
