"""
FBX Converter - Trimesh-based (No Blender Required)
Converts FBX files to OBJ, STL, or GLB using trimesh library

This is a pure Python solution that doesn't require Blender installation.
Uses trimesh with assimp backend to load FBX files.
"""

import trimesh
import os
import sys
from pathlib import Path
import logging
import numpy as np
import math


class FBXConverter:
    """Convert FBX files using trimesh (no Blender needed)"""

    def __init__(self, filepath):
        self.filepath = filepath
        self.mesh = None

    def load(self):
        """Load FBX file using trimesh"""
        try:
            # Load with trimesh (uses assimp backend for FBX)
            loaded = trimesh.load(self.filepath, force='mesh')

            # Handle Scene vs Trimesh
            if isinstance(loaded, trimesh.Scene):
                meshes = list(loaded.geometry.values())

                if len(meshes) == 0:
                    raise ValueError("Scene contains no meshes")
                elif len(meshes) == 1:
                    self.mesh = meshes[0]
                else:
                    # Merge multiple meshes
                    self.mesh = trimesh.util.concatenate(meshes)

            elif isinstance(loaded, trimesh.Trimesh):
                self.mesh = loaded
            else:
                raise ValueError(f"Unexpected type: {type(loaded)}")

            if not isinstance(self.mesh, trimesh.Trimesh):
                raise ValueError(f"Final mesh is not Trimesh: {type(self.mesh)}")

            return True

        except Exception as e:
            logging.error(f"Failed to load FBX: {e}")
            return False

    def validate_geometry(self):
        """Basic geometry validation"""
        if self.mesh is None:
            return False, "No mesh loaded"

        if len(self.mesh.vertices) < 3:
            return False, f"Too few vertices: {len(self.mesh.vertices)}"

        if len(self.mesh.faces) < 1:
            return False, f"Too few faces: {len(self.mesh.faces)}"

        # Check for NaN/Inf
        vertices_np = np.array(self.mesh.vertices)
        if np.any(np.isnan(vertices_np)) or np.any(np.isinf(vertices_np)):
            return False, "Mesh contains NaN or Inf coordinates"

        # Remove degenerate faces
        original_face_count = len(self.mesh.faces)
        self.mesh.remove_degenerate_faces()
        removed = original_face_count - len(self.mesh.faces)

        if removed > 0:
            logging.info(f"Filtered {removed} degenerate faces")

        if len(self.mesh.faces) < 1:
            return False, "All faces were degenerate"

        return True, "Valid"

    def export_obj(self, output_path):
        """Export to OBJ format"""
        try:
            self.mesh.export(output_path, file_type='obj')
            return os.path.exists(output_path)
        except Exception as e:
            logging.error(f"OBJ export failed: {e}")
            return False

    def export_stl(self, output_path):
        """Export to STL format"""
        try:
            self.mesh.export(output_path, file_type='stl')
            return os.path.exists(output_path)
        except Exception as e:
            logging.error(f"STL export failed: {e}")
            return False

    def export_glb(self, output_path):
        """Export to GLB format"""
        try:
            self.mesh.export(output_path, file_type='glb')
            return os.path.exists(output_path)
        except Exception as e:
            logging.error(f"GLB export failed: {e}")
            return False


def sanitize_filename(path):
    """Convert path to safe filename"""
    path = path.replace(os.sep, "__")
    path = path.replace("/", "__")
    for c in [' ', '(', ')', '[', ']', '{', '}', ',', ';', ':']:
        path = path.replace(c, '_')
    return path


if __name__ == "__main__":
    # Test conversion
    if len(sys.argv) < 3:
        print("Usage: python fbx_trimesh_converter.py <input.fbx> <output.stl/obj/glb>")
        sys.exit(1)

    input_file = sys.argv[1]
    output_file = sys.argv[2]

    converter = FBXConverter(input_file)

    if not converter.load():
        print(f"Failed to load {input_file}")
        sys.exit(1)

    is_valid, reason = converter.validate_geometry()
    if not is_valid:
        print(f"Invalid geometry: {reason}")
        sys.exit(1)

    # Determine output format
    ext = Path(output_file).suffix.lower()

    if ext == '.obj':
        success = converter.export_obj(output_file)
    elif ext == '.stl':
        success = converter.export_stl(output_file)
    elif ext == '.glb':
        success = converter.export_glb(output_file)
    else:
        print(f"Unsupported format: {ext}")
        sys.exit(1)

    if success:
        print(f"Successfully converted to {output_file}")
    else:
        print(f"Conversion failed")
        sys.exit(1)
