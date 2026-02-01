"""
STL Diagnostic Tool
Quick analysis of STL files to detect issues like point clouds, holes, etc.

Usage:
    python stl_diagnostic.py <stl_file_or_directory>
"""

import struct
import sys
import os
from pathlib import Path


def analyze_stl(filepath):
    """
    Analyze an STL file and report potential issues

    Args:
        filepath: Path to STL file

    Returns:
        dict: Analysis results
    """
    try:
        with open(filepath, 'rb') as f:
            # Read header
            header = f.read(80)

            # Read triangle count
            triangle_count_bytes = f.read(4)
            if len(triangle_count_bytes) < 4:
                return {'error': 'File too small - truncated header'}

            triangle_count = struct.unpack('<I', triangle_count_bytes)[0]

            # Expected size
            expected_size = 80 + 4 + (triangle_count * 50)
            actual_size = os.path.getsize(filepath)

            # Check file integrity
            if actual_size != expected_size:
                return {
                    'error': 'Size mismatch',
                    'triangles': triangle_count,
                    'expected_size': expected_size,
                    'actual_size': actual_size
                }

            # Read all triangles and collect statistics
            vertices_set = set()
            min_coords = [float('inf')] * 3
            max_coords = [float('-inf')] * 3

            for i in range(triangle_count):
                # Skip normal (12 bytes)
                f.read(12)

                # Read 3 vertices (9 floats total)
                for vertex_idx in range(3):
                    v = struct.unpack('<fff', f.read(12))

                    # Track unique vertices (rounded to avoid floating point issues)
                    vertices_set.add((round(v[0], 6), round(v[1], 6), round(v[2], 6)))

                    # Track bounds
                    for axis in range(3):
                        min_coords[axis] = min(min_coords[axis], v[axis])
                        max_coords[axis] = max(max_coords[axis], v[axis])

                # Skip attribute bytes (2 bytes)
                f.read(2)

            # Calculate bounding box
            bbox_size = [max_coords[i] - min_coords[i] for i in range(3)]

            # Calculate density (triangles per unit volume)
            volume = bbox_size[0] * bbox_size[1] * bbox_size[2]
            density = triangle_count / volume if volume > 0 else 0

            # Detect issues
            issues = []

            if triangle_count < 100:
                issues.append(f"Very low triangle count ({triangle_count})")

            if len(vertices_set) / triangle_count > 2.5:
                issues.append("Possible point cloud (vertices >> triangles)")

            if volume < 1.0:
                issues.append(f"Very small mesh (volume: {volume:.6f})")

            if any(s < 0.01 for s in bbox_size):
                issues.append(f"Very thin mesh (bbox: {bbox_size[0]:.3f} x {bbox_size[1]:.3f} x {bbox_size[2]:.3f})")

            return {
                'triangles': triangle_count,
                'unique_vertices': len(vertices_set),
                'file_size': actual_size,
                'bbox': bbox_size,
                'volume': volume,
                'density': density,
                'issues': issues
            }

    except Exception as e:
        return {'error': str(e)}


def format_report(filepath, analysis):
    """Format analysis report"""
    print(f"\n{'=' * 70}")
    print(f"File: {os.path.basename(filepath)}")
    print(f"{'=' * 70}")

    if 'error' in analysis:
        print(f"❌ ERROR: {analysis['error']}")
        if 'expected_size' in analysis:
            print(f"   Expected: {analysis['expected_size']:,} bytes")
            print(f"   Actual:   {analysis['actual_size']:,} bytes")
        return

    print(f"Triangles:       {analysis['triangles']:,}")
    print(f"Unique Vertices: {analysis['unique_vertices']:,}")
    print(f"File Size:       {analysis['file_size']:,} bytes")
    print(f"Bounding Box:    {analysis['bbox'][0]:.3f} x {analysis['bbox'][1]:.3f} x {analysis['bbox'][2]:.3f}")
    print(f"Volume:          {analysis['volume']:.6f}")
    print(f"Density:         {analysis['density']:.2f} tri/unit³")

    if analysis['issues']:
        print(f"\n⚠️  ISSUES DETECTED:")
        for issue in analysis['issues']:
            print(f"   • {issue}")
    else:
        print(f"\n✅ No obvious issues detected")


def main():
    if len(sys.argv) < 2:
        print("Usage: python stl_diagnostic.py <stl_file_or_directory>")
        sys.exit(1)

    path = sys.argv[1]

    if os.path.isfile(path):
        # Single file
        analysis = analyze_stl(path)
        format_report(path, analysis)

    elif os.path.isdir(path):
        # Directory - analyze all STL files
        stl_files = list(Path(path).glob("*.stl"))

        if not stl_files:
            print(f"No STL files found in {path}")
            sys.exit(1)

        print(f"\nAnalyzing {len(stl_files)} STL files...")

        # Collect problematic files
        problematic = []

        for stl_file in sorted(stl_files):
            analysis = analyze_stl(stl_file)

            if 'error' in analysis or analysis.get('issues'):
                problematic.append((stl_file, analysis))

        # Report problematic files
        if problematic:
            print(f"\n{'=' * 70}")
            print(f"Found {len(problematic)} files with issues:")
            print(f"{'=' * 70}")

            for stl_file, analysis in problematic:
                format_report(stl_file, analysis)

        else:
            print(f"\n✅ All {len(stl_files)} files appear healthy!")

    else:
        print(f"Error: {path} is not a valid file or directory")
        sys.exit(1)


if __name__ == "__main__":
    main()
