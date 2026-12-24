---
module: patient_intake
screen: tablet
route: /p/intake
related_endpoints:
  - GET /api/v1/patient_intake/public/intakes/current
  - POST /api/v1/patient_intake/public/intakes/current/submit
related_permissions: []
related_paths:
  - backend/app/modules/patient_intake/tablet.py
  - backend/app/modules/patient_intake/frontend/pages/p/intake/index.vue
last_verified_commit: 0011d7ef
screenshots:
  - patient_intake/tablet-welcome.png
  - patient_intake/tablet-personal.png
  - patient_intake/tablet-sign.png
---

# Tablet del paciente (primera visita)

Es la página que ve el paciente cuando recepción genera el enlace o el QR desde
su ficha («Pedir sus datos al paciente»). El enlace sirve una sola vez y caduca a
los 30 minutos; si no abre, hay que pedir uno nuevo en recepción.

1. Bienvenida y aviso de privacidad, con una casilla para confirmar que lo ha leído.
2. Datos personales (rellenados desde la ficha) y cuestionario de salud en varios
   pasos cortos. Lo que se deja en blanco queda sin responder.
3. Revisar y firmar con el dedo, y «Enviar a recepción».

Si es menor de 18 años, recepción confirma antes quién lo rellena como
representante. Nada llega a la ficha hasta que lo revisan recepción y la doctora.
Las elecciones de comunicación todavía no se recogen en esta pantalla.

![Bienvenida](../../../screenshots/patient_intake/tablet-welcome.png)
![Datos personales](../../../screenshots/patient_intake/tablet-personal.png)
![Firma](../../../screenshots/patient_intake/tablet-sign.png)
