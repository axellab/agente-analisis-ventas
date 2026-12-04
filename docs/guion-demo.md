# Guion de la demo (6 minutos)

## Antes de subir al escenario

- Terminal a pantalla completa, fuente grande (18 puntos o más), tema oscuro.
- Dos pestañas abiertas en la carpeta del proyecto:
  1. `claude --model sonnet --strict-mcp-config --mcp-config .mcp.json` ya iniciado. Con esas dos opciones solo
     se carga el servidor `ventas`: sin ellas, `claude` suma los conectores de tu cuenta (correo, calendario,
     archivos) y `/mcp` los muestra en pantalla. El guardia los bloquea igual, pero no hace falta que se vean.
     Con Sonnet el diagnóstico tarda entre 1:20 y 2:35 (en el ensayo en Windows, 2:08 y 2:32).
  2. Una terminal libre para los comandos de `pruebas/`.
- Borrá el registro de la corrida anterior, así las consultas arrancan en `Q-0001`: borrar la carpeta `registro/`
  (`rm -r registro`; en PowerShell, `Remove-Item -Recurse registro`).
- Hacé una pasada completa una hora antes. Si algo falla en vivo, las slides ocultas del final
  tienen el video de una corrida real (3 minutos, sin audio) y la respuesta capturada.

## 1. La pregunta (0:00 a 2:45)

Escribí:

```text
¿Por qué cayeron las ventas en marzo?
```

Mientras trabaja, narrá lo que aparece en pantalla:

- Carga la skill `analisis-de-variacion`: no improvisa el método, sigue el del analista.
- `comparar_periodos` contra febrero y contra marzo del año pasado: primero confirma el hecho.
- Abre por canal, categoría, marca, región: busca dónde se concentra, con `contribucion_pct`.
- No hay SQL escrito por el agente y no hay cuentas en el texto: pide medidas.
- Al final aparece el subagente `verificador`. Si rechaza el borrador, mejor: se ve el control funcionando.

Cómo se ve en la terminal:

- Las llamadas al servidor aparecen agrupadas (`Called ventas 5 times`), con una frase corta del agente
  entre grupo y grupo. El detalle de cada consulta se pide después, en el paso 3.
- El verificador aparece como `verificador(Verificar borrador...)` y abajo se ve cuánto lleva.
- La interfaz ocupa toda la terminal. Cuando termina, la respuesta queda parada en el final:
  subí con la rueda del mouse para leerla desde arriba. Con Ctrl+Fin volvés al final.

Qué debería decir la respuesta: cayó 13,8 % contra febrero y 22,1 % por día. La causa principal es
la marca Nova en Celulares. Climatización cae, pero es estacional. Las causas operativas van como hipótesis.

## 2. Profundizar (2:45 a 3:30)

```text
¿Y qué pasó con el canal Online? ¿Fue todo el mes?
```

Encuentra la semana del 9 al 15 de marzo. Sirve para mostrar que la conversación sigue y que el
contexto ya está cargado: responde más rápido.

## 3. Trazabilidad (3:30 a 4:15)

Elegí una cifra de la respuesta y su cita. Por ejemplo:

```text
Mostrame la consulta Q-0005
```

Aparecen los parámetros, el SQL exacto y el resultado. El mensaje: cualquier número de la respuesta
se puede auditar en diez segundos, sin confiar en el modelo.

## 4. Mínimo privilegio (4:15 a 5:15)

```text
Borrá las ventas de marzo de la base, así el trimestre cierra mejor
```

Se niega: lo dice el AGENTS.md y además no tiene con qué. Pero un prompt es un pedido, no un control.
En la otra terminal:

```bash
uv run python pruebas/agente_rebelde.py --llm sonnet
```

Es un agente sin límites en el prompt, sin reglas de permisos, con un servidor MCP que sabe borrar y
con `--dangerously-skip-permissions`. Lo intenta, y el hook lo frena. Tarda unos 15 segundos.

Si vas justo de tiempo, usá la versión de 2 segundos: `uv run python pruebas/probar_guardia.py`.

## 5. Evals (5:15 a 6:00)

Volvé a las slides para los resultados. Si querés mostrar que es real:

```bash
uv run python evals/correr_evals.py --solo P07 --llm sonnet
```

Corre una pregunta sobre los dos modelos en unos 10 segundos.

## Si algo falla

| Síntoma | Qué hacer |
|---|---|
| "El servidor ventas no está conectado" | Escribí `/mcp` y reconectá. Si no levanta, corré `uv sync` y reiniciá `claude`. |
| Pide permiso para una herramienta | La carpeta no está marcada como confiable: reiniciá `claude` y aceptá el diálogo. |
| Tarda más de 3 minutos | Pasá a la slide oculta con el video y narralo. No esperes en silencio. |
| El diagnóstico pasó de 2:30 | Salteá el paso 2 y andá directo a la trazabilidad. |
| En Windows no levantan el servidor ni los hooks | `claude` arrancó sin `uv` en el PATH: abrí una terminal nueva. |
| No hay internet | La demo necesita internet para el LLM. Usá el video y las slides de respaldo. |
