using System.Collections.Generic;
using UnityEngine;

namespace RobotArena
{
    /// <summary>
    /// Water on the new maps (the harbour's shallow sea, the flooded streets, the mine's sump)
    /// drags at a walking or driving machine: the deeper it wades, the slower it goes. Nothing
    /// ever drowns: the deepest wadeable water slows to about half speed. Hovering machines ride
    /// over it untouched. MapData registers each water surface when it builds the map.
    /// </summary>
    public static class Wading
    {
        struct Body { public float level; public Vector2[] outline; public Rect box; }

        static readonly List<Body> bodies = new List<Body>();

        /// <summary>Depth at which the drag stops growing (the harbour's sea is at most 4.5 m).</summary>
        public const float FullDepth = 4.5f;

        public static void Clear() => bodies.Clear();

        public static void Add(float level, Vector2[] outline)
        {
            if (outline == null || outline.Length < 3) return;
            Vector2 lo = outline[0], hi = outline[0];
            foreach (var p in outline) { lo = Vector2.Min(lo, p); hi = Vector2.Max(hi, p); }
            bodies.Add(new Body { level = level, outline = outline, box = Rect.MinMaxRect(lo.x, lo.y, hi.x, hi.y) });
        }

        /// <summary>Water depth over the ground at p (0 when dry).</summary>
        public static float Depth(Vector3 p)
        {
            if (bodies.Count == 0) return 0f;
            var q = new Vector2(p.x, p.z);
            float best = 0f;
            foreach (var b in bodies)
            {
                if (!b.box.Contains(q) || !Inside(b.outline, q)) continue;
                float d = b.level - BattleGround.HeightAt(p.x, p.z);
                if (d > best) best = d;
            }
            return best;
        }

        /// <summary>Speed multiplier for a machine standing at p: 1 on dry land, about 0.55 at full depth.</summary>
        public static float SpeedFactor(Vector3 p)
        {
            float d = Depth(p);
            if (d <= 0.2f) return 1f;
            return Mathf.Lerp(1f, 0.55f, Mathf.Clamp01((d - 0.2f) / (FullDepth - 0.2f)));
        }

        static bool Inside(Vector2[] poly, Vector2 q)
        {
            bool inside = false;
            for (int i = 0, j = poly.Length - 1; i < poly.Length; j = i++)
            {
                Vector2 a = poly[i], b = poly[j];
                if ((a.y > q.y) != (b.y > q.y) && q.x < (b.x - a.x) * (q.y - a.y) / (b.y - a.y) + a.x) inside = !inside;
            }
            return inside;
        }
    }
}
