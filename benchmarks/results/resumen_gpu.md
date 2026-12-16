# Resumen de búsquedas: Bonsai 2B vs Qwen3.5-4B

`benchmarks/benchmark_resumen.py`, 2026-12-12 07:32, llamacpp_ngl=99.

| modelo | consulta | páginas | notas (car.) | TTFT s | total s | ~tok/s |
|---|---|---|---|---|---|---|
| Ternary-Bonsai-2-2B-Q2_0 | noticias de Cali hoy | 0 | 1102 | 1.3 | 5.2 | 24.0 |
| Ternary-Bonsai-2-2B-Q2_0 | noticias de Cali hoy | 3 | 2916 | 2.4 | 5.3 | 25.1 |
| Ternary-Bonsai-2-2B-Q2_0 | busca las mejores canciones de salsa | 0 | 1187 | 1.2 | 5.4 | 24.1 |
| Ternary-Bonsai-2-2B-Q2_0 | busca las mejores canciones de salsa | 3 | 1089 | 1.2 | 7.1 | 22.8 |
| Qwen3.5-4B-Q4_K_M | noticias de Cali hoy | 0 | 1102 | 3.4 | 16.4 | 6.2 |
| Qwen3.5-4B-Q4_K_M | noticias de Cali hoy | 3 | 2916 | 6.2 | 17.8 | 6.8 |
| Qwen3.5-4B-Q4_K_M | busca las mejores canciones de salsa | 0 | 1187 | 3.0 | 18.6 | 6.6 |
| Qwen3.5-4B-Q4_K_M | busca las mejores canciones de salsa | 3 | 1089 | 2.8 | 16.8 | 6.2 |

## Respuestas

**Ternary-Bonsai-2-2B-Q2_0**, «noticias de Cali hoy», páginas=0:
> Hoy en 2026 se reportaron un triple homicidio en el Valle del Lili, donde dos hombres y una mujer fueron encontradas muertas dentro de una camioneta. Además, el norte ha confirmado un caso similar con tres muertos en una camioneta. También se menciona un terremoto de magnitud 7.4 que mató al menos 111 personas en Colombia.

No se encontró información sobre noticias de Cali hoy en general, solo los reportajes sobre el homicidio.

**Ternary-Bonsai-2-2B-Q2_0**, «noticias de Cali hoy», páginas=3:
> Hoy en Cali se reportaron un masacre en una camioneta donde se encontraron a dos hombres y una mujer muertos. También se mencionó un triple homicidio en Valle del Lili donde tres personas murieron. Además, un terremoto de magnitud 7.4 afectó a varias ciudades como Pereira y Cali, causando colapsos en edificios y daños a infraestructuras.

**Ternary-Bonsai-2-2B-Q2_0**, «busca las mejores canciones de salsa», páginas=0:
> He encontrado una lista de las 500 mejores canciones de salsa en Spotify por Angelicaptg, con más de 500 canciones que puedes escuchar y bailar. También hay videos en YouTube como "Las Mejores Salsas de Todos los Tiempos Mix" que recomiendan las canciones que hacen mover tus pies. Además, se mencionan canciones como "La Universidad de la Salsa" de El Gran Combo de Puerto Rico.

No se encontraron notas con fechas específicas o datos numéricos que contradicen lo anterior.

**Ternary-Bonsai-2-2B-Q2_0**, «busca las mejores canciones de salsa», páginas=3:
> He encontrado una lista de las 500 mejores canciones de salsa en Spotify por Angelicaptg, que incluye más de 500 canciones para bailar. También hay una lista de las mejores salsas de todos los tiempos en YouTube de un canal llamado "Mix de Todos los Tiempos". Además, se menciona que "El Gran Combo de Puerto Rico" le llama a sus canciones "la universidad de la salsa". Finalmente, hay recomendaciones para bailar salsa en una plataforma llamada go&dance.

No hay información sobre fechas específicas ni nombres de artistas en los resultados, pero los sitios mencionan que las listas están actualizadas para el año 2026.

**Qwen3.5-4B-Q4_K_M**, «noticias de Cali hoy», páginas=0:
> Hoy en Cali se reportó una masacre en el Valle del Lili donde se encontraron tres personas muertas dentro de una camioneta. Además, fuentes confirmaron que las víctimas habían sido citadas en el lugar donde fueron asesinadas. También se publicó un pronóstico del clima para este viernes que incluye informes sobre cómo los fenómenos meteorológicos pueden afectar la seguridad en la ciudad.

**Qwen3.5-4B-Q4_K_M**, «noticias de Cali hoy», páginas=3:
> Hoy en Cali se confirmó una masacre donde tres personas murieron dentro de una camioneta en el Valle del Lili. Además, los medios reportaron que el ataque ocurrió al sur de la ciudad y que se trata de un triple homicidio. También se mencionó que el clima para este viernes podría afectar la seguridad en los sectores clave de la ciudad.

**Qwen3.5-4B-Q4_K_M**, «busca las mejores canciones de salsa», páginas=0:
> He encontrado varias listas de las mejores canciones de salsa que puedes escuchar ahora mismo. Una de las más recientes es una playlist de Spotify con más de 500 canciones seleccionadas para bailar antes de morir. También hay una lista de YouTube que destaca la canción "Cali pachanguero" del Grupo Niche, a quien llaman la "universidad de la salsa". Además, un sitio de baile recomienda canciones específicas para quienes ya llevan tiempo practicando la salsa en todo el mundo.

**Qwen3.5-4B-Q4_K_M**, «busca las mejores canciones de salsa», páginas=3:
> He encontrado una lista actualizada en 2026 que incluye las mejores salsas de todos los tiempos en un video de YouTube. También se menciona que El Gran Combo de Puerto Rico es conocido como la "universidad de la salsa" por su gran influencia en el género. Además, hay una playlist de Spotify con más de 500 canciones seleccionadas para que puedas escuchar y bailar antes de morir.


Búsqueda: «noticias de Cali hoy» pág=0 1.7 s, «noticias de Cali hoy» pág=3 5.1 s, «busca las mejores canciones de salsa» pág=0 4.0 s, «busca las mejores canciones de salsa» pág=3 1.8 s
