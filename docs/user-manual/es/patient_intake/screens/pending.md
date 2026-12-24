---
module: patient_intake
screen: pending
route: /patient-intake
related_endpoints:
  - GET /api/v1/patient_intake/pending/admin
  - GET /api/v1/patient_intake/pending/clinical
  - POST /api/v1/patient_intake/intakes/request
related_permissions:
  - patient_intake.issue
  - patient_intake.review_admin
  - patient_intake.review_clinical
related_paths:
  - backend/app/modules/patient_intake/router.py
  - backend/app/modules/patient_intake/frontend/pages/patient-intake/index.vue
last_verified_commit: 0011d7ef
screenshots:
  - patient_intake/staff-pending.png
  - patient_intake/staff-review.png
---

# Datos de pacientes por revisar

Recepción (contacto) y la doctora (salud) ven aquí lo que los pacientes han
escrito en la tablet. La misma tarjeta aparece en el resumen de la ficha, junto a
la acción rápida «Pedir sus datos al paciente».

- **Revisar** abre la comparación entre lo que hay en la ficha y lo que ha escrito
  el paciente. Se elige qué aceptar; lo que queda en blanco nunca borra datos y lo
  que no cambia no se toca.
- **Marcar como revisado** cierra una revisión sin nada que aplicar; **Descartar** la elimina.
- Las respuestas de salud tienen su propio permiso de revisión (el de la doctora).

![Tarjeta pendiente](../../../screenshots/patient_intake/staff-pending.png)
![Revisión](../../../screenshots/patient_intake/staff-review.png)
