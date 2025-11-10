#!/usr/bin/env python3
from requests import get
import argparse
import os
import json
import re
import sys

# --- helpers ---
def sanitize_filename(name: str) -> str:
    """Elimina/sustituye caracteres problemáticos para nombres de ficheros."""
    if not name:
        return ""
    name = name.strip()
    # sustituir barras y caracteres no deseados
    name = re.sub(r'[\\/:\.\ "*?<>|]+', '', name)
    # limitar longitud razonable
    return name[:200]  + '.pdf'

def downloadFile(fileId, path): 
    url = f'https://normativatecnica.adif.es/ntw/action/DocumentacionController/descargarDocumentoAnexo?idDoc={fileId}'
    response = get(url)
    if (not response) : raise Exception(f'Error bad Response code: {response.status_code}')

    with open(path, "wb") as file:
        file.write(response.content)
# --- API recursion ---
def process_document_attachments(parent_doc_id: str, download_dir: str, flat: bool = False, verbose: bool = True):
    """
    Llama a:
      https://normativatecnica.adif.es/ntw/action/DocumentacionController/getDocumentosAnexos?idDocPadre={parent_doc_id}
    Extrae de la respuesta JSON la lista `data` y, para cada elemento, usa el campo en la
    posición 0 como `file_id` (el que hay que pasar a `download_file`).
    Construye un nombre de fichero seguro usando el file_id y, si existe, el nombre original
    en posición 1. Crea `download_dir` si no existe y llama a download_file(file_id, dest_path).
    Devuelve una lista de resultados con el estado de cada intento.

    Parámetros:
      - parent_doc_id: id del documento padre (idDocPadre).
      - download_dir: directorio donde guardar los anexos.
      - verbose: si True imprime mensajes informativos.

    Resultado:
      Una lista de diccionarios con claves:
        - file_id (str)
        - filename (str or None)
        - dest_path (str)
        - downloaded (bool)
        - error (str or None)
    """
    import os
    import re
    from requests import get

    url = f'https://normativatecnica.adif.es/ntw/action/DocumentacionController/getDocumentosAnexos?idDocPadre={parent_doc_id}'
    results = []
    try:
        resp = get(url)
    except Exception as e:
        if verbose:
            print(f"Error realizando GET a {url}: {e}")
        return [{'file_id': None, 'filename': None, 'dest_path': None, 'downloaded': False, 'error': str(e)}]

    if verbose:
        print(f"Response for getDocumentosAnexos(idDocPadre={parent_doc_id}): {resp.status_code}")

    if not resp.ok:
        err = f"Bad status code: {resp.status_code}"
        if verbose:
            print(err)
        return [{'file_id': None, 'filename': None, 'dest_path': None, 'downloaded': False, 'error': err}]

    try:
        payload = resp.json()
    except ValueError as e:
        err = f"Respuesta no JSON válida: {e}"
        if verbose:
            print(err)
        return [{'file_id': None, 'filename': None, 'dest_path': None, 'downloaded': False, 'error': err}]

    data = payload.get('data', [])
    if not data:
        if verbose:
            print(f"No hay anexos en la respuesta para idDocPadre={parent_doc_id}")
        return []

    if not flat : os.makedirs(download_dir, exist_ok=True)

    for item in data:
        # item expected to be a list/array, item[0] -> file_id, item[1] -> filename (si existe)
        try:
            file_id = item[0]
        except Exception:
            if verbose:
                print(f"Elemento inesperado en 'data': {item}")
            results.append({'file_id': None, 'filename': None, 'dest_path': None, 'downloaded': False, 'error': 'Formato de item inesperado'})
            continue

        filename = None
        if len(item) > 1:
            filename = item[1]

        safe_name = sanitize_filename(filename) or ""
        dest_filename = f"{file_id}_{safe_name}" if safe_name else str(file_id)
        dest_path = download_dir if flat else os.path.join(download_dir, dest_filename)

        # Intentar llamar a download_file(file_id, dest_path)
        try:
            downloadFile(file_id, dest_path)
            if verbose:
                print(f"Descargado: {file_id} -> {dest_path}")
            results.append({'file_id': file_id, 'filename': filename, 'dest_path': dest_path, 'downloaded': True, 'error': None})
        except NameError:
            # download_file no definida en este contexto
            msg = "download_file no definida; omitiendo descarga"
            if verbose:
                print(f"{msg} para {file_id} ('{filename}') -> {dest_path}")
            results.append({'file_id': file_id, 'filename': filename, 'dest_path': dest_path, 'downloaded': False, 'error': msg})
        except Exception as e:
            err = f"Error descargando {file_id}: {e}"
            if verbose:
                print(err)
            results.append({'file_id': file_id, 'filename': filename, 'dest_path': dest_path, 'downloaded': False, 'error': str(e)})

    return results
def recurseFolder(folderId, verbose=True, flat=False, output_dir='downloads', current_path=None):
    """
    Recorre la carpeta y devuelve (nodes_list, folder_tree).
    folder_tree = {
      'id': folderId,
      'name': nombre_de_carpeta_o_folderId,
      'folders': [...subtrees...],
      'documents': [{'id': ..., 'name': ...}, ...]
    }
    """
    if current_path is None:
        current_path = []

    url = f'https://normativatecnica.adif.es/ntw/action/CarpetaController/getObjetosCarpeta?idCarpeta={folderId}'
    response = get(url)

    if verbose:
        print(f"Response for {folderId}: {response.status_code}")

    nodes = []
    # Nombre de la carpeta: si current_path tiene elementos, el último es el nombre de esta carpeta:
    folder_name = current_path[-1] if current_path else folderId
    folder_node = {'id': folderId, 'name': folder_name, 'folders': [], 'documents': []}

    if not response.ok:
        # mensaje formateado con f-string correcto
        print(f"Error: status code ({response.status_code}) on node {folderId}", file=sys.stderr)
        return nodes, folder_node

    try:
        data = response.json().get('data', [])
    except ValueError:
        print(f"Error: respuesta JSON no válida para carpeta {folderId}", file=sys.stderr)
        return nodes, folder_node

    for resItem in data:
        # asumo posiciones según tu script original
        # resItem[16] == "" -> carpeta
        # resItem[16] == "Vigente" -> documento
        try:
            item_type_flag = resItem[16]
            item_id = resItem[4]
            item_name = resItem[9]
        except Exception:
            # estructura inesperada
            if verbose:
                print(f"Elemento con formato inesperado en carpeta {folderId}: {resItem}")
            continue

        if item_type_flag == "":
            # carpeta
            child_name = item_name or item_id
            # pasar el nombre de la carpeta al current_path del hijo
            child_nodes, child_tree = recurseFolder(item_id, verbose=verbose, flat=flat, output_dir=output_dir, current_path=current_path + [child_name])
            nodes.extend(child_nodes)
            folder_node['folders'].append(child_tree)
        elif item_type_flag == "Vigente":
            # documento: guardamos id + name
            doc = {'id': item_id, 'name': item_name}
            folder_node['documents'].append(doc)
            nodes.append(item_id)

            # construir ruta de destino según flat o estructura en árbol
            if flat:
                dest_dir = output_dir
            else:
                # current_path representa la ruta desde la raíz hasta la carpeta actual
                dest_dir = os.path.join(output_dir, *current_path) if current_path else output_dir

            os.makedirs(dest_dir, exist_ok=True)
            filename = sanitize_filename(doc['name']) 
            dest_path = os.path.join(dest_dir, filename)

            # llamamos a la función de descarga asumida (download_file). Si no existe,
            # capturamos NameError y lo informamos (sin romper).
            try:
                # download_file debe estar implementada en otro lugar
                process_document_attachments(doc['id'], dest_path, flat)
                if verbose:
                    print(f"Descargado {doc['id']} -> {dest_path}")
            except Exception as e:
                # otro error durante la descarga
                print(f"Error descargando {doc['id']}: {e}", file=sys.stderr)

        else:
            # otros estados — los ignoramos por ahora, pero los podemos registrar si verbose
            if verbose:
                print(f"Ignorado elemento con flag '{item_type_flag}' (id={item_id}, name={item_name}) en carpeta {folderId}")

    return nodes, folder_node

# --- funciones principales ---
def getNodes(root_folder_id, verbose=True, flat=False, output_dir='downloads'):
    nodes, tree = recurseFolder(root_folder_id, verbose=verbose, flat=flat, output_dir=output_dir, current_path=[])
    return nodes, tree

def save_tree(tree, output_dir='downloads', filename='tree.json'):
    os.makedirs(output_dir, exist_ok=True)
    path = os.path.join(output_dir, filename)
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(tree, f, ensure_ascii=False, indent=2)
    return path


def parse_args():
    parser = argparse.ArgumentParser(description="Recorrer árbol de Carpetas y guardar estructura + documentos Vigente.")
    parser.add_argument('--root', '-r', default='0b0003ea801f05a8', help='ID de la carpeta raíz (por defecto el ID que tenía en tu script).')
    parser.add_argument('--output', '-o', default='downloads', help='Directorio base donde guardar los ficheros y el tree.json.')
    parser.add_argument('--flat', action='store_true', help='Si se activa, guarda todos los ficheros en un solo directorio en lugar de árbol de carpetas.')
    parser.add_argument('--verbose', '-v', action='store_true', help='Activa modo verbose.')
    return parser.parse_args()

def main():
    args = parse_args()
    root_id = args.root
    output_dir = args.output
    flat = args.flat
    verbose = args.verbose

    if verbose:
        print("Preparando la descarga ... ")
        print(f"root={root_id} output={output_dir} flat={flat}")

    nodes, tree = getNodes(root_id, verbose=verbose, flat=flat, output_dir=output_dir)

    # Guardar árbol en JSON
    tree_path = save_tree(tree, output_dir=output_dir, filename='tree.json')
    print(f'Se han encontrado {len(nodes)} objetos Vigente para descargar.')
    print(f'Estructura de árbol guardada en: {tree_path}')

if __name__ == "__main__":
    main()
