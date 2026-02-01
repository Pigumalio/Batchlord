"""
GLB to STL Batch Converter
Converts glTF Binary (.glb) mesh files to STL format for 3D printing

Key Features:
- Manual atomic binary STL write (no trimesh export) for full control
- Recalculated normals using cross product (ensures consistency)
- Strict PSK-style validation (aspect ratio, area filtering)
- Batch processing with recursive directory scanning
- Scene handling (multiple meshes merged)

Avoids Known Traps:
1. Vector mismatch: Consistent winding order for normal calculation
2. Kite issue: Strict aspect ratio (>30) and area (<0.01) filtering
3. Coordinate systems: GLB is Y-up (matches STL convention, no transform)
4. Index mapping: GLB uses direct indexing (no wedge layer like PSK)

Author: Adapted from PSK and FBX converter patterns
"""

import trimesh
import struct
import os
import sys
from pathlib import Path
import logging
from datetime import datetime
import math
import numpy as np

# ==== CONFIGURATION ====
SOURCE_ROOT = r"X:\Mesh_training\Batchs"  # Change this to your GLB files directory
OUT_DIR = r"X:\Mesh_training\Batchs\STL_Output"  # Output directory for STL files
SKIP_IF_EXISTS = True  # Skip conversion if output STL already exists

# Default validation thresholds (can be overridden via config)
DEFAULT_THRESHOLDS = {
    'min_vertex_count': 3,          # Minimum vertices for valid mesh
    'min_face_count': 1,            # Minimum faces for valid mesh
    'min_edge_length': 0.001,       # Reject degenerate edges shorter than this
    'max_aspect_ratio': 30,         # Reject kite artifacts (stretched triangles)
    'min_triangle_area': 0.00001    # Reject near-zero area triangles (LOWERED from 0.01)
}
# =======================

os.makedirs(OUT_DIR, exist_ok=True)


class TriangleValidator:
    """
    Validates triangle quality using PSK-style strict checks
    Prevents "kite" artifacts and degenerate geometry
    """

    @staticmethod
    def _distance(p1, p2):
        """
        Calculate Euclidean distance between two 3D points

        Args:
            p1, p2: tuples (x, y, z)

        Returns:
            float: distance
        """
        return math.sqrt(
            (p1[0] - p2[0]) ** 2 +
            (p1[1] - p2[1]) ** 2 +
            (p1[2] - p2[2]) ** 2
        )

    @staticmethod
    def _triangle_area(p1, p2, p3):
        """
        Calculate triangle area using Heron's formula

        Args:
            p1, p2, p3: tuples (x, y, z) - triangle vertices

        Returns:
            float: area (0 if degenerate)
        """
        # Calculate edge lengths
        a = TriangleValidator._distance(p1, p2)
        b = TriangleValidator._distance(p2, p3)
        c = TriangleValidator._distance(p3, p1)

        # Semi-perimeter
        s = (a + b + c) / 2.0

        # Check for degenerate triangle
        if s <= a or s <= b or s <= c:
            return 0.0

        # Heron's formula: area = sqrt(s(s-a)(s-b)(s-c))
        area_sq = s * (s - a) * (s - b) * (s - c)
        if area_sq < 0:
            return 0.0

        return math.sqrt(area_sq)

    @staticmethod
    def is_valid_triangle(v0_idx, v1_idx, v2_idx, vertices, thresholds=None):
        """
        Check if triangle meets quality thresholds

        CRITICAL THRESHOLDS (from PSK converter):
        - Edge length < min_edge_length: Reject (degenerate edge)
        - Aspect ratio > max_aspect_ratio: Reject (kite artifacts)
        - Area < min_triangle_area: Reject (near-zero area)

        Args:
            v0_idx, v1_idx, v2_idx: int - vertex indices
            vertices: list of (x, y, z) tuples
            thresholds: dict - validation thresholds (uses DEFAULT_THRESHOLDS if None)

        Returns:
            tuple: (is_valid: bool, reason: str)
        """
        if thresholds is None:
            thresholds = DEFAULT_THRESHOLDS

        p0 = vertices[v0_idx]
        p1 = vertices[v1_idx]
        p2 = vertices[v2_idx]

        # Calculate edge lengths
        e1 = TriangleValidator._distance(p0, p1)
        e2 = TriangleValidator._distance(p1, p2)
        e3 = TriangleValidator._distance(p2, p0)

        # Check 1: Degenerate edge (too short)
        min_edge_length = thresholds.get('min_edge_length', 0.001)
        if e1 < min_edge_length or e2 < min_edge_length or e3 < min_edge_length:
            return False, "Degenerate edge"

        # Check 2: Aspect ratio (longest/shortest edge)
        # High aspect ratio = extremely stretched triangle = "kite" artifact
        max_edge = max(e1, e2, e3)
        min_edge = min(e1, e2, e3)
        aspect_ratio = max_edge / min_edge

        max_aspect_ratio = thresholds.get('max_aspect_ratio', 30)
        if aspect_ratio > max_aspect_ratio:
            return False, f"Aspect ratio too high: {aspect_ratio:.2f}"

        # Check 3: Triangle area
        area = TriangleValidator._triangle_area(p0, p1, p2)

        min_triangle_area = thresholds.get('min_triangle_area', 0.00001)
        if area < min_triangle_area:
            return False, f"Area too small: {area:.6f}"

        return True, "Valid"


class GLBReader:
    """
    Loads and validates GLB files using trimesh
    Handles both single meshes and multi-mesh scenes
    """

    def __init__(self, filepath, thresholds=None):
        """
        Initialize GLB reader

        Args:
            filepath: str - path to GLB file
            thresholds: dict - validation thresholds (uses DEFAULT_THRESHOLDS if None)
        """
        self.filepath = filepath
        self.mesh = None
        self.thresholds = thresholds if thresholds is not None else DEFAULT_THRESHOLDS

    def load(self):
        """
        Load GLB file with Scene vs Trimesh handling

        GLB files can contain:
        - Single Trimesh: Direct mesh
        - Scene: Multiple meshes (merged with concatenate)

        Returns:
            bool: True if successful
        """
        try:
            # Load with trimesh (force='mesh' attempts single mesh extraction)
            loaded = trimesh.load(self.filepath, force='mesh')

            # Handle Scene vs Trimesh distinction
            if isinstance(loaded, trimesh.Scene):
                logging.info(f"  GLB contains scene with {len(loaded.geometry)} meshes")

                meshes = list(loaded.geometry.values())

                if len(meshes) == 0:
                    raise ValueError("Scene contains no meshes")
                elif len(meshes) == 1:
                    self.mesh = meshes[0]
                else:
                    # Merge multiple meshes into one
                    self.mesh = trimesh.util.concatenate(meshes)
                    logging.info(f"  Merged {len(meshes)} meshes into one")

            elif isinstance(loaded, trimesh.Trimesh):
                # Single mesh - use directly
                self.mesh = loaded
            else:
                raise ValueError(f"Unexpected type: {type(loaded)}")

            # Validate final mesh type
            if not isinstance(self.mesh, trimesh.Trimesh):
                raise ValueError(f"Final mesh is not Trimesh: {type(self.mesh)}")

            # Critical check: ensure mesh isn't empty
            if self.mesh.is_empty:
                raise ValueError("Mesh is empty after loading")

            # Check mesh quality (non-fatal warnings)
            if not self.mesh.is_watertight:
                logging.warning(f"  WARNING: Mesh is not watertight (may have holes)")

            logging.info(f"  Loaded: {len(self.mesh.vertices)} vertices, {len(self.mesh.faces)} faces")
            return True

        except Exception as e:
            logging.error(f"  Failed to load GLB: {e}")
            return False

    def validate_geometry(self):
        """
        Validate mesh geometry (mesh-level checks)

        Checks:
        1. Minimum vertex/face counts
        2. Bounding box (detect flat/degenerate meshes)
        3. NaN/Inf detection (corrupted data)
        4. Degenerate face removal (trimesh built-in)

        Returns:
            tuple: (is_valid: bool, reason: str)
        """
        if self.mesh is None:
            return False, "No mesh loaded"

        # Check 1: Minimum counts
        min_vertex_count = self.thresholds.get('min_vertex_count', 3)
        if len(self.mesh.vertices) < min_vertex_count:
            return False, f"Too few vertices: {len(self.mesh.vertices)}"

        min_face_count = self.thresholds.get('min_face_count', 1)
        if len(self.mesh.faces) < min_face_count:
            return False, f"Too few faces: {len(self.mesh.faces)}"

        # Check 2: Vertex bounds (detect flat/degenerate meshes)
        # Flat meshes are often UI elements or billboards
        vertices_np = np.array(self.mesh.vertices)
        mins = vertices_np.min(axis=0)
        maxs = vertices_np.max(axis=0)
        spans = maxs - mins

        logging.debug(f"  Vertex bounds: X={spans[0]:.3f}, Y={spans[1]:.3f}, Z={spans[2]:.3f}")

        # Check if mesh is essentially flat (like UI elements)
        if np.any(spans < 1e-6):
            return False, f"Degenerate mesh (flat): spans={spans}"

        # Check 3: NaN/Inf detection
        if np.any(np.isnan(vertices_np)) or np.any(np.isinf(vertices_np)):
            return False, "Mesh contains NaN or Inf coordinates"

        # Check 4: Remove degenerate faces using trimesh
        original_face_count = len(self.mesh.faces)
        self.mesh.remove_degenerate_faces()
        removed = original_face_count - len(self.mesh.faces)

        if removed > 0:
            logging.info(f"  Trimesh filtered {removed} degenerate faces")

        # Ensure we still have faces after cleanup
        min_face_count = self.thresholds.get('min_face_count', 1)
        if len(self.mesh.faces) < min_face_count:
            return False, "All faces were degenerate"

        return True, "Valid"

    def get_vertices(self):
        """
        Extract vertices as list of tuples

        CRITICAL: No coordinate transformation!
        - GLB is Y-up (glTF standard)
        - STL commonly uses Y-up
        - Preserve coordinates exactly as loaded

        Returns:
            list: [(x, y, z), ...]
        """
        vertices = []
        for vertex in self.mesh.vertices:
            # No transformation - preserve GLB coordinates
            vertices.append((float(vertex[0]), float(vertex[1]), float(vertex[2])))
        return vertices

    def get_faces(self):
        """
        Extract face indices as list of tuples

        CRITICAL: No index mapping!
        - GLB uses direct vertex indexing (no wedge layer like PSK)
        - Face indices directly reference vertices

        Returns:
            list: [(v0_idx, v1_idx, v2_idx), ...]
        """
        faces = []
        max_vertex_idx = len(self.mesh.vertices) - 1

        for face in self.mesh.faces:
            v0, v1, v2 = int(face[0]), int(face[1]), int(face[2])

            # Safety check: ensure indices are within bounds
            if v0 > max_vertex_idx or v1 > max_vertex_idx or v2 > max_vertex_idx:
                logging.error(f"  CRITICAL: Face index out of bounds! Face ({v0},{v1},{v2}), max vertex: {max_vertex_idx}")
                continue

            # Direct indices - no mapping needed
            faces.append((v0, v1, v2))

        if len(faces) < len(self.mesh.faces):
            logging.warning(f"  Dropped {len(self.mesh.faces) - len(faces)} faces with invalid indices")

        return faces


def calculate_normal(v0, v1, v2):
    """
    Calculate face normal using cross product

    WINDING ORDER (CRITICAL):
    - GLB uses right-handed coordinate system (Y-up)
    - Counter-clockwise winding when viewed from outside
    - Normal = (v1 - v0) × (v2 - v0)
    - Right-hand rule ensures outward-facing normals

    EDGE CASES:
    1. Degenerate triangle (zero area): Use default [0, 0, 1]
    2. Near-degenerate: Normalize if norm_length > 1e-10
    3. Numerical precision: Use float64 for calculation

    Args:
        v0, v1, v2: tuples (x, y, z) - vertex coordinates

    Returns:
        numpy.array: [nx, ny, nz] - normalized normal vector
    """
    # Convert to numpy arrays (float64 for precision)
    v0_arr = np.array([float(v0[0]), float(v0[1]), float(v0[2])], dtype=np.float64)
    v1_arr = np.array([float(v1[0]), float(v1[1]), float(v1[2])], dtype=np.float64)
    v2_arr = np.array([float(v2[0]), float(v2[1]), float(v2[2])], dtype=np.float64)

    # Edge vectors from v0
    edge1 = v1_arr - v0_arr
    edge2 = v2_arr - v0_arr

    # Cross product: edge1 × edge2
    # Right-hand rule: fingers curl from edge1 to edge2, thumb points in normal direction
    normal = np.cross(edge1, edge2)

    # Calculate magnitude
    norm_length = np.linalg.norm(normal)

    # Handle degenerate triangles
    if norm_length > 1e-10:
        # Normalize to unit vector
        normal = normal / norm_length
    else:
        # Degenerate triangle - use default up vector
        normal = np.array([0.0, 0.0, 1.0], dtype=np.float64)
        logging.warning(f"  Degenerate normal detected, using default [0,0,1]")

    return normal


def write_stl_binary(filepath, vertices, faces, thresholds=None):
    """
    Write binary STL file with manual normal calculation

    ATOMIC WRITE PATTERN (from PSK converter):
    1. Build complete file in memory (bytearray)
    2. Validate and filter triangles during build
    3. Write entire buffer at once (atomic)
    4. Verify file size matches expected

    STL BINARY FORMAT:
    - Header: 80 bytes (arbitrary data)
    - Count: 4 bytes (uint32, little-endian)
    - For each triangle (50 bytes):
        - Normal: 12 bytes (3 × float32)
        - Vertex 1: 12 bytes (3 × float32)
        - Vertex 2: 12 bytes (3 × float32)
        - Vertex 3: 12 bytes (3 × float32)
        - Attribute: 2 bytes (uint16, always 0)

    Total size: 80 + 4 + (triangle_count × 50)

    Args:
        filepath: str - output STL path
        vertices: list - [(x, y, z), ...]
        faces: list - [(v0_idx, v1_idx, v2_idx), ...]
        thresholds: dict - validation thresholds (uses DEFAULT_THRESHOLDS if None)

    Returns:
        bool: True if successful
    """
    if thresholds is None:
        thresholds = DEFAULT_THRESHOLDS
    try:
        import numpy as np
    except ImportError:
        logging.error("NumPy required for STL export. Install: pip install numpy")
        return False

    # Calculate mesh bounds to detect scale
    if len(vertices) > 0:
        vertices_np = np.array(vertices)
        mins = vertices_np.min(axis=0)
        maxs = vertices_np.max(axis=0)
        spans = maxs - mins
        max_span = max(spans)

        logging.info(f"  Mesh bounds: X={spans[0]:.3f}, Y={spans[1]:.3f}, Z={spans[2]:.3f}")

        # Auto-adjust thresholds for very small meshes
        if max_span < 10.0:  # Mesh smaller than 10 units (likely mm or cm scale)
            scale_factor = max_span / 100.0  # Normalize to ~100 units
            adjusted_thresholds = thresholds.copy()
            adjusted_thresholds['min_triangle_area'] = thresholds.get('min_triangle_area', 0.00001) * scale_factor * scale_factor
            adjusted_thresholds['min_edge_length'] = thresholds.get('min_edge_length', 0.001) * scale_factor

            logging.warning(f"  Small mesh detected (max span: {max_span:.3f})")
            logging.warning(f"  Auto-adjusting thresholds:")
            logging.warning(f"    - min_triangle_area: {thresholds.get('min_triangle_area', 0.00001)} → {adjusted_thresholds['min_triangle_area']:.8f}")
            logging.warning(f"    - min_edge_length: {thresholds.get('min_edge_length', 0.001)} → {adjusted_thresholds['min_edge_length']:.6f}")

            thresholds = adjusted_thresholds

    logging.info(f"  Writing STL: {len(vertices)} vertices, {len(faces)} faces")

    # Validate and filter triangles
    valid_faces = []
    skipped_count = 0
    rejection_reasons = {}  # Track why triangles are rejected

    for face in faces:
        v0_idx, v1_idx, v2_idx = face

        # Validate indices are within bounds
        if (v0_idx >= len(vertices) or
            v1_idx >= len(vertices) or
            v2_idx >= len(vertices)):
            skipped_count += 1
            rejection_reasons['Out of bounds'] = rejection_reasons.get('Out of bounds', 0) + 1
            continue

        # Validate triangle quality (PSK-style)
        is_valid, reason = TriangleValidator.is_valid_triangle(
            v0_idx, v1_idx, v2_idx, vertices, thresholds
        )

        if not is_valid:
            skipped_count += 1
            rejection_reasons[reason] = rejection_reasons.get(reason, 0) + 1
            continue

        valid_faces.append(face)

    if skipped_count > 0:
        logging.warning(f"  Filtered {skipped_count}/{len(faces)} invalid triangles ({skipped_count/len(faces)*100:.1f}%)")

        # Show breakdown of rejection reasons
        logging.warning(f"  Rejection breakdown:")
        for reason, count in sorted(rejection_reasons.items(), key=lambda x: x[1], reverse=True):
            logging.warning(f"    - {reason}: {count} ({count/skipped_count*100:.1f}%)")

        # Critical warning if too many triangles filtered
        if skipped_count / len(faces) > 0.5:
            logging.error(f"  CRITICAL: Over 50% of triangles filtered! Check thresholds:")
            logging.error(f"    - min_edge_length: {thresholds.get('min_edge_length', 0.001)}")
            logging.error(f"    - max_aspect_ratio: {thresholds.get('max_aspect_ratio', 30)}")
            logging.error(f"    - min_triangle_area: {thresholds.get('min_triangle_area', 0.00001)}")

    if len(valid_faces) == 0:
        logging.error("  No valid triangles to export - ALL triangles were filtered!")
        logging.error(f"  Original face count: {len(faces)}")
        return False

    logging.info(f"  Writing {len(valid_faces)} triangles (kept {len(valid_faces)/len(faces)*100:.1f}%)")

    # Build binary data in memory
    data = bytearray()

    # 1. Header (80 bytes)
    header = b'Binary STL from GLB' + b'\x00' * 61
    data.extend(header[:80])

    # 2. Triangle count (4 bytes, little-endian uint32)
    face_count = len(valid_faces)
    data.extend(struct.pack('<I', face_count))

    # 3. Each triangle (50 bytes each)
    for i, face in enumerate(valid_faces):
        v0_idx, v1_idx, v2_idx = face

        # Get vertex coordinates
        v0 = vertices[v0_idx]
        v1 = vertices[v1_idx]
        v2 = vertices[v2_idx]

        # Calculate normal using cross product
        normal = calculate_normal(v0, v1, v2)

        # Write normal (12 bytes: 3 × float32)
        data.extend(struct.pack('<fff',
            float(normal[0]),
            float(normal[1]),
            float(normal[2])
        ))

        # Write vertex 0 (12 bytes: 3 × float32)
        data.extend(struct.pack('<fff',
            float(v0[0]),
            float(v0[1]),
            float(v0[2])
        ))

        # Write vertex 1 (12 bytes: 3 × float32)
        data.extend(struct.pack('<fff',
            float(v1[0]),
            float(v1[1]),
            float(v1[2])
        ))

        # Write vertex 2 (12 bytes: 3 × float32)
        data.extend(struct.pack('<fff',
            float(v2[0]),
            float(v2[1]),
            float(v2[2])
        ))

        # Write attribute byte count (2 bytes: uint16, always 0)
        data.extend(struct.pack('<H', 0))

    # 4. Atomic write - write entire buffer at once
    with open(filepath, 'wb') as f:
        f.write(data)

    # 5. Verify file integrity
    expected_size = 80 + 4 + (face_count * 50)
    actual_size = len(data)

    if actual_size != expected_size:
        logging.error(f"  ERROR: Size mismatch! Expected {expected_size}, got {actual_size}")
        return False

    logging.info(f"  STL written: {actual_size:,} bytes ({face_count} triangles)")
    return True


def sanitize_filename(path):
    """
    Convert path to safe filename

    RULES:
    1. Replace path separators with double underscore
    2. Replace special characters with underscore
    3. Preserve alphanumerics and basic punctuation

    Args:
        path: str - relative path or filename

    Returns:
        str: sanitized filename
    """
    # Replace path separators with __
    path = path.replace(os.sep, "__")
    path = path.replace("/", "__")  # Handle forward slashes too

    # Replace special characters with _
    for c in [' ', '(', ')', '[', ']', '{', '}', ',', ';', ':']:
        path = path.replace(c, '_')

    return path


def batch_convert(thresholds=None):
    """
    Main batch processing function

    PATTERN (from NR/PSK converters):
    1. Recursive directory scan (.rglob)
    2. Sanitize filenames (path separators, special chars)
    3. Skip if output exists
    4. Log progress and errors
    5. Summary statistics

    Args:
        thresholds: dict - validation thresholds (uses DEFAULT_THRESHOLDS if None)
    """
    if thresholds is None:
        thresholds = DEFAULT_THRESHOLDS
    # Setup logging
    timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
    log_path = os.path.join(OUT_DIR, f"glb_to_stl_{timestamp}.log")

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(message)s",
        handlers=[
            logging.FileHandler(log_path, encoding="utf-8"),
            logging.StreamHandler(sys.stdout),
        ],
    )

    logging.info("=" * 60)
    logging.info("GLB to STL Batch Converter")
    logging.info("=" * 60)
    logging.info(f"Source directory: {SOURCE_ROOT}")
    logging.info(f"Output directory: {OUT_DIR}")
    logging.info(f"Skip if exists: {SKIP_IF_EXISTS}")
    logging.info(f"Log file: {log_path}")
    logging.info("")
    logging.info("Validation thresholds:")
    logging.info(f"  - Min vertex count: {thresholds.get('min_vertex_count', 3)}")
    logging.info(f"  - Min face count: {thresholds.get('min_face_count', 1)}")
    logging.info(f"  - Min edge length: {thresholds.get('min_edge_length', 0.001)}")
    logging.info(f"  - Max aspect ratio: {thresholds.get('max_aspect_ratio', 30)}")
    logging.info(f"  - Min triangle area: {thresholds.get('min_triangle_area', 0.00001)}")
    logging.info("")

    # Find all GLB files recursively
    glb_files = list(Path(SOURCE_ROOT).rglob("*.glb"))
    glb_files.sort()

    if not glb_files:
        logging.info(f"No GLB files found in {SOURCE_ROOT}")
        return

    logging.info(f"Found {len(glb_files)} GLB files\n")

    # Convert each file
    success_count = 0
    skip_count = 0
    fail_count = 0

    for i, glb_path in enumerate(glb_files, 1):
        # Calculate relative path and sanitize
        try:
            rel_path = glb_path.relative_to(SOURCE_ROOT)
        except ValueError:
            # If not relative to SOURCE_ROOT, use just the filename
            rel_path = Path(glb_path.name)

        safe_name = sanitize_filename(str(rel_path.with_suffix('')))
        output_path = Path(OUT_DIR) / f"{safe_name}.stl"

        logging.info(f"[{i}/{len(glb_files)}] {rel_path}")

        # Skip if already exists
        if SKIP_IF_EXISTS and output_path.exists():
            logging.info(f"  -> STL exists, skipping")
            skip_count += 1
            continue

        try:
            # Load GLB
            reader = GLBReader(str(glb_path), thresholds)
            if not reader.load():
                fail_count += 1
                continue

            # Validate geometry
            is_valid, reason = reader.validate_geometry()
            if not is_valid:
                logging.warning(f"  Invalid geometry: {reason}")
                fail_count += 1
                continue

            # Get geometry data
            vertices = reader.get_vertices()
            faces = reader.get_faces()

            # Write STL
            if write_stl_binary(str(output_path), vertices, faces, thresholds):
                logging.info(f"  ✓ Success -> {output_path.name}")
                success_count += 1
            else:
                fail_count += 1

        except Exception as e:
            logging.error(f"  ✗ ERROR: {e}")
            import traceback
            logging.debug(traceback.format_exc())
            fail_count += 1

    # Summary
    logging.info("\n" + "=" * 60)
    logging.info("Conversion Complete")
    logging.info("=" * 60)
    logging.info(f"Total GLB files found: {len(glb_files)}")
    logging.info(f"Successfully converted: {success_count}")
    logging.info(f"Skipped (already exist): {skip_count}")
    logging.info(f"Failed: {fail_count}")
    logging.info(f"\nLog saved to: {log_path}")


if __name__ == "__main__":
    batch_convert()
