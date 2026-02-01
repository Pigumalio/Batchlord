"""
Pure Python PSK to OBJ/STL Converter
Converts Unreal Engine PSK mesh files to OBJ or STL format without Blender
"""

import struct
import os
import sys
from pathlib import Path
import logging
from datetime import datetime
import math

# ==== CONFIGURATION ====
SOURCE_ROOT = r"X:\Mesh_training\mesh\organique"
OUT_DIR = r"X:\Mesh_training\mesh\Output_script"
SKIP_IF_EXISTS = True
# =======================

# Global variable for output format (will be set by user choice)
OUTPUT_FORMAT = None  # 'OBJ' or 'STL'

os.makedirs(OUT_DIR, exist_ok=True)


class PSKReader:
    """Reads Unreal Engine PSK (skeletal mesh) files"""

    def __init__(self, filepath):
        self.filepath = filepath
        self.vertices = []
        self.wedges = []  # Wedge to vertex mapping
        self.faces = []

    def read(self):
        """Read and parse PSK file"""
        with open(self.filepath, 'rb') as f:
            while True:
                # Read chunk header
                chunk_header = f.read(32)
                if len(chunk_header) < 32:
                    break

                chunk_id = chunk_header[:20].rstrip(b'\x00').decode('ascii', errors='ignore')
                type_flag = struct.unpack('<I', chunk_header[20:24])[0]
                data_size = struct.unpack('<I', chunk_header[24:28])[0]
                data_count = struct.unpack('<I', chunk_header[28:32])[0]

                logging.debug(f"Chunk: {chunk_id}, Size: {data_size}, Count: {data_count}")

                if chunk_id == 'PNTS0000':
                    # Read vertices (positions)
                    self._read_vertices(f, data_count)
                elif chunk_id == 'VTXW0000':
                    # Read wedges (UV + vertex mapping)
                    self._read_wedges(f, data_count, data_size)
                elif chunk_id == 'FACE0000':
                    # Read faces (triangles) - MUST be read after wedges!
                    self._read_faces(f, data_count)
                else:
                    # Skip unknown chunks
                    f.seek(data_size * data_count, 1)

        logging.info(f"  Loaded {len(self.vertices)} vertices, {len(self.wedges)} wedges, {len(self.faces)} faces")
        return self.vertices, self.faces

    def _read_vertices(self, f, count):
        """Read vertex data (3 floats per vertex: x, y, z)"""
        for _ in range(count):
            x, y, z = struct.unpack('<fff', f.read(12))
            # PSK coordinate system (observed from actual data):
            # PSK: X=width (left-right), Y=depth (front-back), Z=height (up-down)
            # Standard (OBJ/Blender): X=width, Y=height, Z=depth
            # Transformation: OBJ_X = PSK_X, OBJ_Y = PSK_Z, OBJ_Z = PSK_Y
            self.vertices.append((x, z, y))

    def _read_wedges(self, f, count, data_size):
        """Read wedge data (maps face indices to vertex indices)"""
        # VTXW structure (16 bytes):
        # - Point index: short (2 bytes) - index into PNTS array
        # - U coordinate: float (4 bytes) - texture coordinate
        # - V coordinate: float (4 bytes) - texture coordinate
        # - Material index: byte (1 byte)
        # - Reserved: byte (1 byte)
        # - Padding: 2 bytes
        for _ in range(count):
            wedge_data = f.read(data_size)
            if data_size >= 2:
                point_idx = struct.unpack('<H', wedge_data[0:2])[0]
                self.wedges.append(point_idx)
            else:
                # Fallback - assume 1:1 mapping
                self.wedges.append(len(self.wedges))

    def _distance(self, p1, p2):
        """Calculate Euclidean distance between two 3D points"""
        return math.sqrt((p1[0]-p2[0])**2 + (p1[1]-p2[1])**2 + (p1[2]-p2[2])**2)

    def _triangle_area(self, p1, p2, p3):
        """Calculate area of triangle using Heron's formula"""
        a = self._distance(p1, p2)
        b = self._distance(p2, p3)
        c = self._distance(p3, p1)
        s = (a + b + c) / 2.0
        if s <= a or s <= b or s <= c:
            return 0.0
        area_sq = s * (s - a) * (s - b) * (s - c)
        if area_sq < 0:
            return 0.0
        return math.sqrt(area_sq)

    def _is_valid_triangle(self, v0_idx, v1_idx, v2_idx):
        """Check if triangle is valid (not degenerate or extremely stretched)"""
        p0 = self.vertices[v0_idx]
        p1 = self.vertices[v1_idx]
        p2 = self.vertices[v2_idx]

        # Calculate edge lengths
        e1 = self._distance(p0, p1)
        e2 = self._distance(p1, p2)
        e3 = self._distance(p2, p0)

        # Skip if any edge is zero (degenerate)
        if e1 < 0.001 or e2 < 0.001 or e3 < 0.001:
            return False

        # Calculate aspect ratio (longest / shortest edge)
        max_edge = max(e1, e2, e3)
        min_edge = min(e1, e2, e3)
        aspect_ratio = max_edge / min_edge

        # Skip extremely stretched triangles (kite artifacts)
        # Balanced filtering: aspect ratio > 30 (relaxed from 20 to preserve facial detail)
        if aspect_ratio > 30:
            return False

        # Calculate area
        area = self._triangle_area(p0, p1, p2)

        # Skip degenerate triangles (zero area)
        # Less aggressive: area < 0.01 (relaxed from 0.1 to preserve small facial triangles)
        if area < 0.01:
            return False

        return True

    def _read_faces(self, f, count):
        """Read face data (triangle indices + material info)"""
        skipped_invalid = 0
        skipped_degenerate = 0

        for _ in range(count):
            # Each face: 3 wedge indices (shorts) + material index + aux material + smoothing groups
            data = struct.unpack('<HHHBBI', f.read(12))
            wedge0, wedge1, wedge2 = data[0], data[1], data[2]

            # Map wedge indices to vertex indices
            if len(self.wedges) > 0:
                # Validate wedge indices
                if wedge0 >= len(self.wedges) or wedge1 >= len(self.wedges) or wedge2 >= len(self.wedges):
                    skipped_invalid += 1
                    continue

                # Get actual vertex indices from wedges
                v0 = self.wedges[wedge0]
                v1 = self.wedges[wedge1]
                v2 = self.wedges[wedge2]
            else:
                # No wedges - use indices directly (fallback)
                v0, v1, v2 = wedge0, wedge1, wedge2

            # Validate vertex indices
            if v0 >= len(self.vertices) or v1 >= len(self.vertices) or v2 >= len(self.vertices):
                skipped_invalid += 1
                continue

            # Validate triangle quality - skip degenerate/stretched triangles
            if not self._is_valid_triangle(v0, v1, v2):
                skipped_degenerate += 1
                continue

            # Keep original winding order
            self.faces.append((v0, v1, v2))

        if skipped_invalid > 0 or skipped_degenerate > 0:
            logging.info(f"  Skipped {skipped_invalid} invalid, {skipped_degenerate} degenerate faces")


def write_obj(filepath, vertices, faces):
    """Write OBJ file (simple text format)"""
    with open(filepath, 'w') as f:
        # Write header
        f.write("# OBJ file generated from PSK\n")
        f.write(f"# Vertices: {len(vertices)}\n")
        f.write(f"# Faces: {len(faces)}\n\n")

        # Write vertices
        for v in vertices:
            f.write(f"v {v[0]:.6f} {v[1]:.6f} {v[2]:.6f}\n")

        f.write("\n")

        # Write faces (OBJ uses 1-indexed vertices, not 0-indexed!)
        for face in faces:
            f.write(f"f {face[0]+1} {face[1]+1} {face[2]+1}\n")


def read_obj(filepath):
    """Read OBJ file and return vertices and faces"""
    vertices = []
    faces = []

    with open(filepath, 'r') as f:
        for line in f:
            line = line.strip()
            if line.startswith('v '):
                # Vertex line: v x y z
                parts = line.split()
                vertices.append((float(parts[1]), float(parts[2]), float(parts[3])))
            elif line.startswith('f '):
                # Face line: f v1 v2 v3 (1-indexed, convert to 0-indexed)
                parts = line.split()
                # Handle faces like "f 1/1/1 2/2/2 3/3/3" or just "f 1 2 3"
                v1 = int(parts[1].split('/')[0]) - 1
                v2 = int(parts[2].split('/')[0]) - 1
                v3 = int(parts[3].split('/')[0]) - 1
                faces.append((v1, v2, v3))

    return vertices, faces


def write_stl_binary(filepath, vertices, faces):
    """Write binary STL file"""
    try:
        import numpy as np
    except ImportError:
        logging.error("NumPy is required for STL export. Install with: pip install numpy")
        return False

    logging.info(f"  Writing STL: {len(vertices)} vertices, {len(faces)} faces")

    # Build complete binary data in memory first
    data = bytearray()

    # 1. Header (80 bytes)
    header = b'Binary STL from PSK' + b'\x00' * 61
    data.extend(header[:80])

    # 2. Triangle count (4 bytes, little-endian unsigned int)
    face_count = len(faces)
    data.extend(struct.pack('<I', face_count))

    # 3. Each triangle (50 bytes each)
    for i, face in enumerate(faces):
        v0_idx, v1_idx, v2_idx = face

        # Get vertex coordinates as plain Python floats
        v0 = vertices[v0_idx]
        v1 = vertices[v1_idx]
        v2 = vertices[v2_idx]

        # Calculate normal using numpy
        v0_arr = np.array([float(v0[0]), float(v0[1]), float(v0[2])])
        v1_arr = np.array([float(v1[0]), float(v1[1]), float(v1[2])])
        v2_arr = np.array([float(v2[0]), float(v2[1]), float(v2[2])])

        edge1 = v1_arr - v0_arr
        edge2 = v2_arr - v0_arr
        normal = np.cross(edge1, edge2)
        norm_length = np.linalg.norm(normal)

        if norm_length > 1e-10:
            normal = normal / norm_length
        else:
            normal = np.array([0.0, 0.0, 1.0])

        # Write triangle data (50 bytes total)
        # Normal (12 bytes: 3 floats)
        data.extend(struct.pack('<fff', float(normal[0]), float(normal[1]), float(normal[2])))

        # Vertex 0 (12 bytes: 3 floats)
        data.extend(struct.pack('<fff', float(v0[0]), float(v0[1]), float(v0[2])))

        # Vertex 1 (12 bytes: 3 floats)
        data.extend(struct.pack('<fff', float(v1[0]), float(v1[1]), float(v1[2])))

        # Vertex 2 (12 bytes: 3 floats)
        data.extend(struct.pack('<fff', float(v2[0]), float(v2[1]), float(v2[2])))

        # Attribute byte count (2 bytes: unsigned short, always 0)
        data.extend(struct.pack('<H', 0))

    # Write all data at once
    with open(filepath, 'wb') as f:
        f.write(data)

    # Verify file was written correctly
    expected_size = 80 + 4 + (face_count * 50)
    actual_size = len(data)

    if actual_size != expected_size:
        logging.error(f"  ERROR: Data size mismatch! Expected {expected_size}, got {actual_size}")
        return False

    logging.info(f"  STL written: {actual_size} bytes ({face_count} triangles)")
    return True


def convert_obj_to_stl(obj_path, stl_path):
    """Convert OBJ file to STL"""
    vertices, faces = read_obj(obj_path)
    write_stl_binary(stl_path, vertices, faces)


def convert_psk_to_obj(psk_path, obj_path):
    """Convert a single PSK file to OBJ"""
    try:
        # Read PSK
        reader = PSKReader(psk_path)
        vertices, faces = reader.read()

        if not vertices or not faces:
            logging.warning(f"  Empty mesh, skipping")
            return False

        # Write OBJ
        write_obj(obj_path, vertices, faces)
        logging.info(f"  OK - Exported to {os.path.basename(obj_path)}")
        return True

    except Exception as e:
        logging.error(f"  ERROR - Conversion failed: {e}")
        import traceback
        traceback.print_exc()
        return False


def sanitize_filename(path):
    """Convert path to safe filename"""
    path = path.replace(os.sep, "__")
    for c in [' ', '(', ')', '[', ']', '{', '}', ',', ';', ':']:
        path = path.replace(c, '_')
    return path


def main():
    global OUTPUT_FORMAT

    # Check for command-line argument for format
    if len(sys.argv) > 1:
        arg_format = sys.argv[1].strip().upper()
        if arg_format in ['S', 'O', 'STL', 'OBJ']:
            OUTPUT_FORMAT = 'STL' if arg_format in ['S', 'STL'] else 'OBJ'
            print("=" * 50)
            print(f"PSK Converter - Format: {OUTPUT_FORMAT}")
            print("=" * 50)
            print()
        else:
            print("Invalid format argument. Use 'S', 'O', 'STL', or 'OBJ'")
            sys.exit(1)
    else:
        # Ask user for output format
        print("=" * 50)
        print("PSK Converter - Choose Output Format")
        print("=" * 50)
        print()

        while True:
            choice = input("Des STL ou des OBJ ? [S/O]: ").strip().upper()
            if choice in ['S', 'O']:
                OUTPUT_FORMAT = 'STL' if choice == 'S' else 'OBJ'
                break
            print("Choix invalide. Tapez 'S' pour STL ou 'O' pour OBJ.")

        print()

    format_name = "STL" if OUTPUT_FORMAT == 'STL' else "OBJ"

    # Setup logging after format choice
    log_path = os.path.join(OUT_DIR, f"psk_to_{format_name.lower()}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.log")
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(message)s",
        handlers=[
            logging.FileHandler(log_path, encoding="utf-8"),
            logging.StreamHandler(sys.stdout),
        ],
    )

    logging.info(f"=== PSK to {format_name} Converter (Pure Python) ===")
    logging.info(f"Source: {SOURCE_ROOT}")
    logging.info(f"Output: {OUT_DIR}")
    logging.info(f"Format: {format_name}")
    logging.info(f"Log: {log_path}")

    # Check numpy if STL output
    if OUTPUT_FORMAT == 'STL':
        try:
            import numpy as np
            logging.info("NumPy found (required for STL)")
        except ImportError:
            logging.error("NumPy required for STL output. Install: pip install numpy")
            sys.exit(1)

    # Find all PSK files
    psk_files = list(Path(SOURCE_ROOT).rglob("*.psk"))
    psk_files.sort()

    if not psk_files:
        logging.info(f"No PSK files found in {SOURCE_ROOT}")
        return

    logging.info(f"Found {len(psk_files)} PSK files\n")

    # Convert each file
    success_count = 0
    skip_count = 0
    fail_count = 0

    for i, psk_path in enumerate(psk_files, 1):
        rel_path = psk_path.relative_to(SOURCE_ROOT)
        safe_name = sanitize_filename(str(rel_path.with_suffix('')))

        # Determine output path based on format
        if OUTPUT_FORMAT == 'OBJ':
            output_path = Path(OUT_DIR) / f"{safe_name}.obj"
        else:
            output_path = Path(OUT_DIR) / f"{safe_name}.stl"

        logging.info(f"[{i}/{len(psk_files)}] {rel_path}")

        # Skip if already exists
        if SKIP_IF_EXISTS and output_path.exists():
            logging.info(f"  -> {format_name} exists, skipping")
            skip_count += 1
            continue

        try:
            if OUTPUT_FORMAT == 'OBJ':
                # Direct PSK to OBJ
                if convert_psk_to_obj(str(psk_path), str(output_path)):
                    success_count += 1
                else:
                    fail_count += 1
            else:
                # PSK -> STL (direct conversion, no intermediate OBJ)
                reader = PSKReader(str(psk_path))
                vertices, faces = reader.read()

                if not vertices or not faces:
                    logging.warning(f"  Empty mesh, skipping")
                    fail_count += 1
                    continue

                # Write STL directly from PSK data
                write_stl_binary(str(output_path), vertices, faces)

                logging.info(f"  OK - Exported to {output_path.name}")
                success_count += 1

        except Exception as e:
            logging.error(f"  ERROR - Conversion failed: {e}")
            import traceback
            traceback.print_exc()
            fail_count += 1

    # Summary
    logging.info("\n=== Conversion Complete ===")
    logging.info(f"Total PSK files: {len(psk_files)}")
    logging.info(f"Successfully converted: {success_count}")
    logging.info(f"Skipped (already exist): {skip_count}")
    logging.info(f"Failed: {fail_count}")


if __name__ == "__main__":
    main()
