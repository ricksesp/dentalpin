---
module: reports
screen: production_by_professional
route: /reports/payments/production-by-professional
related_endpoints:
  - GET /api/v1/reports/payments/production-by-professional
  - GET /api/v1/reports/payments/production-by-professional/rates
  - POST /api/v1/reports/payments/production-by-professional/rates
  - PATCH /api/v1/reports/payments/production-by-professional/rates/{rate_id}
  - GET /api/v1/reports/payments/production-by-professional/works/{work_id}/lab
  - POST /api/v1/reports/payments/production-by-professional/works/{work_id}/lab
  - PATCH /api/v1/reports/payments/production-by-professional/works/{work_id}/lab/{entry_id}
  - DELETE /api/v1/reports/payments/production-by-professional/works/{work_id}/lab/{entry_id}
related_permissions:
  - reports.production.read
  - reports.production.manage
related_paths:
  - backend/app/modules/reports/frontend/pages/reports/payments/production-by-professional.vue
  - backend/app/modules/reports/frontend/components/settings/ProfessionalRatesSettingsPage.vue
  - backend/app/modules/reports/frontend/plugins/settings.client.ts
last_verified_commit: 0000000
---

# Producción por profesional

En **Informes → Cobros**, abre **Producción por profesional**. El informe está
disponible para quienes tienen permiso de lectura de producción. Los administradores lo tienen por defecto.

![Informe de producción con datos sintéticos](../../../../screenshots/reports/production-by-professional-es.png)

1. Elige **Desde** y **Hasta** y pulsa **Consultar**. Se incluyen ambos días
   según la hora de la clínica.
2. Elige un profesional, **Todos los profesionales** o **Sin profesional**.
3. Elige **Ordenar por** (Fecha, Paciente o Importe) y usa la flecha para
   cambiar el sentido. Pulsa **Consultar** para aplicar y guardar la elección
   en la URL. La descarga y la impresión siguen ese orden dentro de cada
   profesional. La impresión indica el criterio y el sentido.
4. Revisa las filas de cada profesional, su subtotal, los subtotales por
   tratamiento y el total del periodo mostrado. Cada fila corresponde a un
   tratamiento realizado o a una sesión completada. Los importes negativos
   aparecen con su signo y se incluyen en la suma.
5. Usa **Exportar CSV** para descargar el detalle filtrado con la referencia
   interna de la ficha. La pantalla y la impresión muestran el nombre del
   paciente. **Imprimir** abre el diálogo del navegador, donde también puedes
   guardar un PDF.

La producción se toma del importe registrado al realizar el trabajo, incluidos
los descuentos ya aplicados. Las devoluciones y rectificativas no cambian
el total del informe.


## Calcular el importe a pagar

1. Abre **Ajustes → Personas → Porcentajes de profesionales** (`/settings/people/professional-rates`), o pulsa el enlace **Gestionar porcentajes** desde el propio informe. Verás la tabla con todos los profesionales (porcentaje actual o **Sin definir**, fecha de vigencia y nº de cambios) y el historial por doctor. Pulsa **Nuevo porcentaje** e indica el porcentaje y la **Fecha de efecto** para un cambio de condición. Usa **Corregir** solo para erratas: corregir una fecha ya guardada modifica los trabajos desde esa fecha hasta el siguiente cambio.
2. Pulsa el importe en **Laboratorio** para abrir los apuntes de esa fila. El
   botón **+** abre el formulario para añadir uno. Puedes editar o borrar un
   apunte y revisar su total en el diálogo. Introduce los abonos como importes
   negativos y mantén la nota libre de datos de pacientes.
3. Revisa **Mitad del laboratorio** y **A pagar**. El importe a pagar aplica
   el porcentaje al importe del trabajo y resta la mitad del laboratorio. El
   resultado se redondea a céntimos en cada fila. Un resultado negativo
   aparece en rojo. Las filas sin porcentaje muestran un aviso y quedan fuera
   de los subtotales a pagar.
4. Guarda el **CSV** al pagar. El informe está en vivo y una corrección
   posterior puede cambiar el resultado. Los subtotales por profesional y
   el total del periodo aparecen al final del CSV. **Imprimir** incluye las
   columnas del cálculo.

Para añadir o corregir porcentajes y gestionar apuntes de laboratorio hace falta el permiso de gestión de producción.

Marca **Incluir el nombre del paciente en el CSV** si lo necesitas para la
liquidación. La casilla empieza desmarcada y se recuerda en la pestaña durante
la sesión del navegador, para tu usuario y clínica.
