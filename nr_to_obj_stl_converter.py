"""
Pure Python NinjaRipper (.nr) to OBJ/STL Converter
Converts NinjaRipper 2 mesh files to OBJ or STL format without Blender
Based on reverse-engineering of the io_import_nr Blender plugin
"""

import struct
import os
import sys
from pathlib import Path
import logging
from datetime import datetime

# ==== CONFIGURATION ====
SOURCE_ROOT = r"C:\Users\pierr\AppData\Roaming\Ninja Ripper"
OUT_DIR = r"X:\Mesh_training\mesh\Output_NR"
SKIP_IF_EXISTS = True
# =======================

# Global variable for output format (will be set by user choice)
OUTPUT_FORMAT = None  # 'OBJ' or 'STL'

os.makedirs(OUT_DIR, exist_ok=True)


# NinjaRipper file format constants
NR_MAGIC = 0x5049524E  # 'NRIP'
NR_VERSION = 3

# Tag constants
def create_tag(c0, c1, c2, c3):
    return (ord(c3) << 24) | (ord(c2) << 16) | (ord(c1) << 8) | ord(c0)

TAG_VERT = create_tag('V', 'E', 'R', 'T')
TAG_INDX = create_tag('I', 'N', 'D', 'X')
TAG_VATR = create_tag('V', 'A', 'T', 'R')
TAG_TXTR = create_tag('T', 'X', 'T', 'R')
TAG_GEOM = create_tag('G', 'E', 'O', 'M')
TAG_PROP = create_tag('P', 'R', 'O', 'P')

# Primitive topology
TOPOLOGY_TRIANGLE_LIST = 1
TOPOLOGY_POINT_LIST = 2
TOPOLOGY_LINE_LIST = 3

# Shader stage
SHADER_STAGE_PREVS = 1  # Pre-vertex shader (T-pose/local space)
SHADER_STAGE_VS = 2      # Vertex shader
SHADER_STAGE_DSGS = 3    # Domain/Geometry shader

# Vertex attribute types
VA_TYPE_FLOAT = 0
VA_TYPE_UINT32 = 1
VA_TYPE_UINT16 = 2
VA_TYPE_UINT8 = 3
VA_TYPE_SINT32 = 4
VA_TYPE_SINT16 = 5
VA_TYPE_SINT8 = 6


class VertexAttribute:
    """Describes a single vertex attribute (e.g., POSITION, TEXCOORD, NORMAL)"""
    def __init__(self, semantic, semantic_idx, va_type, offset, comp_count):
        self.semantic = semantic
        self.semantic_idx = semantic_idx
        self.va_type = va_type
        self.offset = offset
        self.comp_count = comp_count

    def get_format(self):
        """Returns struct format string for unpacking"""
        if self.va_type == VA_TYPE_FLOAT:
            return f"{self.comp_count}f"
        elif self.va_type == VA_TYPE_UINT32:
            return f"{self.comp_count}I"
        elif self.va_type == VA_TYPE_UINT16:
            return f"{self.comp_count}H"
        elif self.va_type == VA_TYPE_UINT8:
            return f"{self.comp_count}B"
        elif self.va_type == VA_TYPE_SINT32:
            return f"{self.comp_count}i"
        elif self.va_type == VA_TYPE_SINT16:
            return f"{self.comp_count}h"
        elif self.va_type == VA_TYPE_SINT8:
            return f"{self.comp_count}b"
        else:
            raise RuntimeError(f"Unsupported vertex attribute type: {self.va_type}")


class NRFileReader:
    """Reads and parses NinjaRipper .nr files"""

    def __init__(self, filepath):
        self.filepath = filepath
        self.file = None
        self.chunks = {}  # tag -> list of chunks

    def read_u32(self):
        """Read unsigned 32-bit integer"""
        data = self.file.read(4)
        if len(data) < 4:
            return None
        return struct.unpack('<I', data)[0]

    def read_u16(self):
        """Read unsigned 16-bit integer"""
        data = self.file.read(2)
        if len(data) < 2:
            return None
        return struct.unpack('<H', data)[0]

    def read_u8(self):
        """Read unsigned 8-bit integer"""
        data = self.file.read(1)
        if len(data) < 1:
            return None
        return struct.unpack('<B', data)[0]

    def read_string(self):
        """Read null-terminated string"""
        result = b''
        while True:
            c = self.file.read(1)
            if not c or c == b'\x00':
                return result.decode('utf-8', errors='ignore')
            result += c

    def parse(self):
        """Parse the .nr file and build chunk map"""
        with open(self.filepath, 'rb') as f:
            self.file = f

            # Read header
            magic = self.read_u32()
            if magic != NR_MAGIC:
                raise Exception(f"Invalid NR magic: 0x{magic:08X}")

            version = self.read_u32()
            if version < 3:
                raise Exception(f"Unsupported NR version: {version}")

            reserved0 = self.read_u32()
            reserved1 = self.read_u32()

            # Read chunks
            file_size = os.path.getsize(self.filepath)
            while f.tell() < file_size:
                chunk_start = f.tell()

                raw_size = self.read_u32()
                tag = self.read_u32()
                idx = self.read_u32()

                if raw_size is None or tag is None or idx is None:
                    break

                # Store chunk info
                chunk = {
                    'tag': tag,
                    'idx': idx,
                    'offset': chunk_start + 12,  # After chunk file header
                    'size': raw_size - 12
                }

                # Add to chunks map
                if tag not in self.chunks:
                    self.chunks[tag] = []
                self.chunks[tag].append(chunk)

                # Skip to next chunk
                f.seek(chunk_start + raw_size)

        return True

    def get_mesh_count(self):
        """Get number of GEOM chunks (meshes)"""
        if TAG_GEOM in self.chunks:
            return len(self.chunks[TAG_GEOM])
        return 0

    def read_geometry(self, mesh_idx):
        """Read geometry chunk and return mesh data"""
        if TAG_GEOM not in self.chunks:
            return None

        if mesh_idx >= len(self.chunks[TAG_GEOM]):
            return None

        geom_chunk = self.chunks[TAG_GEOM][mesh_idx]

        with open(self.filepath, 'rb') as f:
            f.seek(geom_chunk['offset'])

            flags = struct.unpack('<I', f.read(4))[0]
            geom_entries_count = struct.unpack('<I', f.read(4))[0]
            draw_call_id = struct.unpack('<I', f.read(4))[0]
            instance_count = struct.unpack('<I', f.read(4))[0]
            rip_id = struct.unpack('<I', f.read(4))[0]
            group0_id = struct.unpack('<I', f.read(4))[0]
            group1_id = struct.unpack('<I', f.read(4))[0]
            frame_id = struct.unpack('<I', f.read(4))[0]

            # Extract topology and shader stage from flags
            topology = flags & 3
            shader_stage = (flags & 0x1C) >> 2

            # Read geometry entry references
            entry_refs = []
            for _ in range(geom_entries_count):
                entry_tag = struct.unpack('<I', f.read(4))[0]
                entry_idx = struct.unpack('<I', f.read(4))[0]
                entry_refs.append((entry_tag, entry_idx))

            return {
                'topology': topology,
                'shader_stage': shader_stage,
                'entry_refs': entry_refs
            }

    def read_string_from_file(self, f):
        """Read null-terminated string from file handle"""
        result = b''
        while True:
            c = f.read(1)
            if not c or c == b'\x00':
                return result.decode('utf-8', errors='ignore')
            result += c

    def read_vertex_attributes(self, tag, idx):
        """Read vertex attributes (VATR chunk)"""
        if tag not in self.chunks or idx >= len(self.chunks[tag]):
            return None

        chunk = self.chunks[tag][idx]

        with open(self.filepath, 'rb') as f:
            f.seek(chunk['offset'])

            attrib_count = struct.unpack('<I', f.read(4))[0]

            attributes = []
            for _ in range(attrib_count):
                semantic = self.read_string_from_file(f)
                semantic_idx = struct.unpack('<I', f.read(4))[0]
                va_type = struct.unpack('<I', f.read(4))[0]
                offset = struct.unpack('<I', f.read(4))[0]
                comp_count = struct.unpack('<I', f.read(4))[0]

                attr = VertexAttribute(semantic, semantic_idx, va_type, offset, comp_count)
                attributes.append(attr)

            return attributes

    def read_vertices(self, tag, idx):
        """Read vertex data (VERT chunk)"""
        if tag not in self.chunks or idx >= len(self.chunks[tag]):
            return None, None, None

        chunk = self.chunks[tag][idx]

        with open(self.filepath, 'rb') as f:
            f.seek(chunk['offset'])

            vertex_count = struct.unpack('<I', f.read(4))[0]
            vertex_size = struct.unpack('<I', f.read(4))[0]

            # Read all vertex data
            vertex_data = f.read(vertex_count * vertex_size)

            return vertex_count, vertex_size, vertex_data

    def read_indices(self, tag, idx):
        """Read index data (INDX chunk)"""
        if tag not in self.chunks or idx >= len(self.chunks[tag]):
            return None, None

        chunk = self.chunks[tag][idx]

        with open(self.filepath, 'rb') as f:
            f.seek(chunk['offset'])

            index_count = struct.unpack('<I', f.read(4))[0]
            topology = struct.unpack('<I', f.read(4))[0]

            # Read all indices (32-bit integers)
            index_data = f.read(index_count * 4)

            return index_count, index_data

    def extract_positions(self, attributes, vertex_count, vertex_size, vertex_data):
        """Extract 3D positions from vertex data"""
        # Find POSITION attribute
        pos_attr = None
        for attr in attributes:
            if attr.semantic.lower() == 'position':
                pos_attr = attr
                break

        # Fallback: use ATTRIBUTE with 3 components (Unreal Engine)
        if not pos_attr:
            for attr in attributes:
                if attr.semantic.lower() == 'attribute' and attr.comp_count == 3:
                    pos_attr = attr
                    break

        # Fallback: use first attribute with 3 components
        if not pos_attr:
            for attr in attributes:
                if attr.comp_count >= 3:
                    pos_attr = attr
                    break

        if not pos_attr:
            raise Exception("No position attribute found")

        # Unpack positions
        positions = []
        fmt = pos_attr.get_format()

        for i in range(vertex_count):
            vertex_offset = i * vertex_size
            data_offset = vertex_offset + pos_attr.offset

            components = struct.unpack_from('<' + fmt, vertex_data, data_offset)

            # Extract first 3 components as position
            x, y, z = components[0], components[1], components[2]
            positions.append((x, y, z))

        return positions


def write_obj(filepath, vertices, faces):
    """Write OBJ file"""
    with open(filepath, 'w') as f:
        f.write("# OBJ file generated from NinjaRipper .nr\n")
        f.write(f"# Vertices: {len(vertices)}\n")
        f.write(f"# Faces: {len(faces)}\n\n")

        # Write vertices
        for v in vertices:
            f.write(f"v {v[0]:.6f} {v[1]:.6f} {v[2]:.6f}\n")

        f.write("\n")

        # Write faces (OBJ uses 1-indexed vertices)
        for face in faces:
            f.write(f"f {face[0]+1} {face[1]+1} {face[2]+1}\n")


def write_stl_binary(filepath, vertices, faces):
    """Write binary STL file"""
    try:
        import numpy as np
    except ImportError:
        logging.error("NumPy is required for STL export. Install with: pip install numpy")
        return False

    logging.info(f"  Writing STL: {len(vertices)} vertices, {len(faces)} faces")

    # Build complete binary data in memory
    data = bytearray()

    # 1. Header (80 bytes)
    header = b'Binary STL from NinjaRipper' + b'\x00' * 52
    data.extend(header[:80])

    # 2. Triangle count (4 bytes)
    face_count = len(faces)
    data.extend(struct.pack('<I', face_count))

    # 3. Each triangle (50 bytes each)
    for face in faces:
        v0_idx, v1_idx, v2_idx = face

        v0 = np.array(vertices[v0_idx], dtype=float)
        v1 = np.array(vertices[v1_idx], dtype=float)
        v2 = np.array(vertices[v2_idx], dtype=float)

        # Calculate normal
        edge1 = v1 - v0
        edge2 = v2 - v0
        normal = np.cross(edge1, edge2)
        norm_length = np.linalg.norm(normal)

        if norm_length > 1e-10:
            normal = normal / norm_length
        else:
            normal = np.array([0.0, 0.0, 1.0])

        # Pack triangle data (50 bytes)
        data.extend(struct.pack('<fff', float(normal[0]), float(normal[1]), float(normal[2])))
        data.extend(struct.pack('<fff', float(v0[0]), float(v0[1]), float(v0[2])))
        data.extend(struct.pack('<fff', float(v1[0]), float(v1[1]), float(v1[2])))
        data.extend(struct.pack('<fff', float(v2[0]), float(v2[1]), float(v2[2])))
        data.extend(struct.pack('<H', 0))

    # Write atomically
    with open(filepath, 'wb') as f:
        f.write(data)

    # Verify
    expected_size = 80 + 4 + (face_count * 50)
    if len(data) != expected_size:
        logging.error(f"  ERROR: Size mismatch! Expected {expected_size}, got {len(data)}")
        return False

    logging.info(f"  STL written: {len(data)} bytes ({face_count} triangles)")
    return True


def convert_nr_file(nr_path, output_path, output_format):
    """Convert a single .nr file to OBJ or STL"""
    try:
        # Parse .nr file
        reader = NRFileReader(nr_path)
        reader.parse()

        mesh_count = reader.get_mesh_count()
        if mesh_count == 0:
            logging.warning(f"  No meshes found in file")
            return False

        logging.info(f"  Found {mesh_count} mesh(es)")

        # Try both PreVS and VS, pick whichever has better 3D geometry
        best_mesh_data = None
        best_z_span = -1

        for mesh_idx in range(mesh_count):
            geom = reader.read_geometry(mesh_idx)

            if not geom:
                continue

            # Accept both PreVS and VS (skip other stages)
            if geom['shader_stage'] not in [SHADER_STAGE_PREVS, SHADER_STAGE_VS]:
                logging.info(f"  Mesh {mesh_idx}: Skipping (shader stage {geom['shader_stage']})")
                continue

            if geom['topology'] != TOPOLOGY_TRIANGLE_LIST:
                logging.info(f"  Mesh {mesh_idx}: Skipping (not triangle list)")
                continue

            # Find VERT, INDX, VATR chunks
            vert_tag, vert_idx = None, None
            indx_tag, indx_idx = None, None
            vatr_tag, vatr_idx = None, None

            for entry_tag, entry_idx in geom['entry_refs']:
                if entry_tag == TAG_VERT:
                    vert_tag, vert_idx = entry_tag, entry_idx
                elif entry_tag == TAG_INDX:
                    indx_tag, indx_idx = entry_tag, entry_idx
                elif entry_tag == TAG_VATR:
                    vatr_tag, vatr_idx = entry_tag, entry_idx

            if not all([vert_tag, indx_tag, vatr_tag]):
                logging.warning(f"  Mesh {mesh_idx}: Missing required chunks")
                continue

            # Read vertex attributes
            attributes = reader.read_vertex_attributes(vatr_tag, vatr_idx)
            if not attributes:
                logging.warning(f"  Mesh {mesh_idx}: Failed to read attributes")
                continue

            # Read vertices
            vertex_count, vertex_size, vertex_data = reader.read_vertices(vert_tag, vert_idx)
            if not vertex_data:
                logging.warning(f"  Mesh {mesh_idx}: Failed to read vertices")
                continue

            # Skip tiny meshes (UI elements, HUD overlays, etc.)
            MIN_VERTEX_COUNT = 50
            if vertex_count < MIN_VERTEX_COUNT:
                logging.info(f"  Mesh {mesh_idx}: Skipping (only {vertex_count} vertices, likely UI element)")
                continue

            # Read indices
            index_count, index_data = reader.read_indices(indx_tag, indx_idx)
            if not index_data:
                logging.warning(f"  Mesh {mesh_idx}: Failed to read indices")
                continue

            # Extract positions
            positions = reader.extract_positions(attributes, vertex_count, vertex_size, vertex_data)

            # Parse indices into faces
            faces = []
            for i in range(0, index_count, 3):
                idx0, idx1, idx2 = struct.unpack_from('<III', index_data, i * 4)

                # Validate indices
                if idx0 >= vertex_count or idx1 >= vertex_count or idx2 >= vertex_count:
                    continue

                faces.append((idx0, idx1, idx2))

            if not faces:
                logging.warning(f"  Mesh {mesh_idx}: No valid faces")
                continue

            # Calculate Z-span to determine 3D quality
            zs = [p[2] for p in positions]
            z_span = max(zs) - min(zs)

            stage_name = "PreVS" if geom['shader_stage'] == SHADER_STAGE_PREVS else "VS"
            logging.info(f"  Mesh {mesh_idx} ({stage_name}): {vertex_count} verts, {len(faces)} faces, Z-span={z_span:.4f}")

            # Keep track of best mesh (most 3D)
            if z_span > best_z_span:
                best_z_span = z_span
                best_mesh_data = {
                    'positions': positions,
                    'faces': faces,
                    'stage': stage_name,
                    'vertex_count': vertex_count
                }

        # Export the best mesh found
        if best_mesh_data:
            logging.info(f"  Using best mesh: {best_mesh_data['stage']} with Z-span={best_z_span:.4f}")

            if output_format == 'OBJ':
                write_obj(output_path, best_mesh_data['positions'], best_mesh_data['faces'])
            else:
                write_stl_binary(output_path, best_mesh_data['positions'], best_mesh_data['faces'])

            logging.info(f"  OK - Exported to {os.path.basename(output_path)}")
            return True
        else:
            logging.warning(f"  No suitable mesh found for export")
            return False

    except Exception as e:
        logging.error(f"  ERROR - Conversion failed: {e}")
        import traceback
        traceback.print_exc()
        return False


def sanitize_filename(path):
    """Convert path to safe filename"""
    path = path.replace(os.sep, "__")
    for c in [' ', '(', ')', '[', ']', '{', '}', ',', ';', ':', '!', '@', '#']:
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
            print(f"NR Converter - Format: {OUTPUT_FORMAT}")
            print("=" * 50)
            print()
        else:
            print("Invalid format argument. Use 'S', 'O', 'STL', or 'OBJ'")
            sys.exit(1)
    else:
        # Ask user for output format
        print("=" * 50)
        print("NR Converter - Choose Output Format")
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

    # Setup logging
    log_path = os.path.join(OUT_DIR, f"nr_to_{format_name.lower()}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.log")
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(message)s",
        handlers=[
            logging.FileHandler(log_path, encoding="utf-8"),
            logging.StreamHandler(sys.stdout),
        ],
    )

    logging.info(f"=== NR to {format_name} Converter (Pure Python) ===")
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

    # Find all .nr files
    nr_files = list(Path(SOURCE_ROOT).rglob("*.nr"))
    nr_files.sort()

    if not nr_files:
        logging.info(f"No .nr files found in {SOURCE_ROOT}")
        return

    logging.info(f"Found {len(nr_files)} .nr files\n")

    # Convert each file
    success_count = 0
    skip_count = 0
    fail_count = 0

    for i, nr_path in enumerate(nr_files, 1):
        rel_path = nr_path.relative_to(SOURCE_ROOT)
        safe_name = sanitize_filename(str(rel_path.with_suffix('')))

        # Determine output path
        if OUTPUT_FORMAT == 'OBJ':
            output_path = Path(OUT_DIR) / f"{safe_name}.obj"
        else:
            output_path = Path(OUT_DIR) / f"{safe_name}.stl"

        logging.info(f"[{i}/{len(nr_files)}] {rel_path}")

        # Skip if already exists
        if SKIP_IF_EXISTS and output_path.exists():
            logging.info(f"  -> {format_name} exists, skipping")
            skip_count += 1
            continue

        # Convert
        if convert_nr_file(str(nr_path), str(output_path), OUTPUT_FORMAT):
            success_count += 1
        else:
            fail_count += 1

    # Summary
    logging.info("\n=== Conversion Complete ===")
    logging.info(f"Total .nr files: {len(nr_files)}")
    logging.info(f"Successfully converted: {success_count}")
    logging.info(f"Skipped (already exist): {skip_count}")
    logging.info(f"Failed: {fail_count}")


if __name__ == "__main__":
    main()
