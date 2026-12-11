# Política de seguridad

## Versiones con soporte

Solo la última versión publicada en
[Releases](https://github.com/CineKey/cinekey/releases) recibe correcciones de
seguridad.

## Cómo reportar un problema

**No abras un issue público con datos de un cine** (IP, números de serie,
certificados, correos o contraseñas). Usa el
[reporte privado de vulnerabilidades](https://github.com/CineKey/cinekey/security/advisories/new)
de GitHub.

Incluye, si puedes:

- versión de CineKey y de Windows;
- qué esperabas que pasara y qué pasó;
- pasos para reproducirlo con datos **ficticios**;
- el informe de diagnóstico de la app, revisado antes de enviarlo (no lleva
  contraseñas, pero sí IP y serie de las salas).

## Qué se considera una vulnerabilidad

- Ejecución de código o escritura de ficheros fuera de `data/` a partir de un
  KDM, ZIP, correo o respuesta de un equipo.
- Exposición de credenciales, certificados o claves privadas.
- Servicios de red abiertos más allá de lo necesario mientras dura una entrega.
- Saltarse la validación de un certificado o de la firma de un KDM.

## Tiempos de respuesta

Este es un proyecto pequeño y sin ánimo de lucro: se intentará confirmar el
reporte en unos días y publicar una corrección lo antes posible. Gracias por
avisar en privado.
