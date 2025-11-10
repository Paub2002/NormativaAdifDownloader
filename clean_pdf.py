from unstructured.partition.pdf import partition_pdf
from unstructured.cleaners.core import clean_extra_whitespace
import re

# Paso 1: Procesar el PDF con reconocimiento estructural
elements = partition_pdf(
    "documentacionAdif/Apeos de vía. 1ª Edición+M1.pdf",
    strategy="hi_res",        # usa OCR si hay imágenes
    infer_table_structure=True
)

# Paso 2: Extraer texto limpio
text_blocks = []
for el in elements:
    if el.category == "Title":
        continue  # eliminar encabezados/títulos
    if el.category == "Footer":
        continue  # eliminar pies de página
    text = clean_extra_whitespace(el.text)
    # eliminar numeraciones o repeticiones del tipo “TFG – Grau d’Enginyeria Informàtica (UAB)”
    text = re.sub(r'TFG.*UAB', '', text)
    if len(text.strip()) > 0:
        text_blocks.append(text.strip())

# Paso 3: Unir en texto final (listo para embeddings)
final_text = "\n\n".join(text_blocks)

with open("avaluacioTFG_clean.txt", "w", encoding="utf-8") as f:
    f.write(final_text)

print("✅ Texto limpio exportado a avaluacioTFG_clean.txt")
