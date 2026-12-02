using System.Collections.Generic;
using System.IO;
using UnityEngine;

namespace RobotArena
{
    /// <summary>
    /// The detailed map props modelled in Blender (Tools/props): trees with leaf cards,
    /// fractured rocks, houses. Each set is one file, Resources/Props/&lt;Set&gt;.bytes
    /// (format PRP2, see Tools/props/proplib.py), already in Unity space with ambient
    /// occlusion baked into the vertex colours. WorldGen stamps copies of them into the
    /// chunk meshes, so a forest of them still costs a handful of draw calls.
    /// Pure data and maths: the offline preview tool loads the files the same way.
    /// </summary>
    public static class PropLib
    {
        public class Part
        {
            public Vector3[] v, n;
            public Color32[] c;
            public Vector2[] uv;   // leaf cards only
            public int[] t;
            public int Count => v == null ? 0 : v.Length;
        }

        public class Prop
        {
            public string name;
            public float height, radius;
            public Part wood, leaves;
        }

        static readonly Dictionary<string, Prop> props = new Dictionary<string, Prop>();
        static readonly HashSet<string> loadedSets = new HashSet<string>();

        /// <summary>Where the files come from: Resources in the game, a folder in the preview tool.</summary>
        public static System.Func<string, byte[]> Source = DefaultSource;

        static byte[] DefaultSource(string set)
        {
            var ta = Resources.Load<TextAsset>("Props/" + set);
            return ta != null ? ta.bytes : null;
        }

        public static bool Has(string name) => Get(name) != null;

        /// <summary>A prop by name (sets load on first use; null if the file is missing).</summary>
        public static Prop Get(string name)
        {
            if (props.TryGetValue(name, out var p)) return p;
            foreach (var set in new[] { "Trees", "Rocks", "Houses", "Industry" })
            {
                if (loadedSets.Contains(set)) continue;
                Load(set);
                if (props.TryGetValue(name, out p)) return p;
            }
            return null;
        }

        static void Load(string set)
        {
            loadedSets.Add(set);
            byte[] data = null;
            try { data = Source(set); } catch { data = null; }
            if (data == null || data.Length < 8) return;
            using (var br = new BinaryReader(new MemoryStream(data)))
            {
                if (new string(br.ReadChars(4)) != "PRP2") { Debug.LogWarning("[PropLib] " + set + ": bad header"); return; }
                int count = br.ReadInt32();
                for (int i = 0; i < count; i++)
                {
                    var p = new Prop();
                    int len = br.ReadInt32();
                    p.name = System.Text.Encoding.UTF8.GetString(br.ReadBytes(len));
                    p.height = br.ReadSingle();
                    p.radius = br.ReadSingle();
                    p.wood = ReadPart(br, false);
                    p.leaves = ReadPart(br, true);
                    props[p.name] = p;
                }
            }
        }

        static Part ReadPart(BinaryReader br, bool uv)
        {
            int nv = br.ReadInt32(), ni = br.ReadInt32();
            if (nv == 0) return null;
            var part = new Part { v = new Vector3[nv], n = new Vector3[nv], c = new Color32[nv], t = new int[ni] };
            if (uv) part.uv = new Vector2[nv];
            for (int i = 0; i < nv; i++)
            {
                part.v[i] = new Vector3(br.ReadSingle(), br.ReadSingle(), br.ReadSingle());
                part.n[i] = new Vector3(br.ReadSingle(), br.ReadSingle(), br.ReadSingle());
                var b = br.ReadBytes(4);
                part.c[i] = new Color32(b[0], b[1], b[2], b[3]);
                if (uv) part.uv[i] = new Vector2(br.ReadSingle(), br.ReadSingle());
            }
            for (int i = 0; i < ni; i++) part.t[i] = br.ReadUInt16();
            return part;
        }

        /// <summary>
        /// Copies a part into a chunk mesh at pos, turned by yaw and scaled. tint
        /// multiplies the colours (1 = as modelled) so one model gives many trees.
        /// </summary>
        public static void Stamp(PropMesh pm, Part part, Vector3 pos, float yaw, float scale, Color tint)
        {
            if (part == null) return;
            var rot = Quaternion.Euler(0f, yaw, 0f);
            int baseIndex = pm.v.Count;
            bool tinted = tint != Color.white;
            for (int i = 0; i < part.v.Length; i++)
            {
                pm.v.Add(pos + rot * (part.v[i] * scale));
                pm.n.Add(rot * part.n[i]);
                var c = part.c[i];
                if (tinted) c = new Color32((byte)Mathf.Min(255f, c.r * tint.r), (byte)Mathf.Min(255f, c.g * tint.g), (byte)Mathf.Min(255f, c.b * tint.b), c.a);
                pm.c.Add(c);
            }
            if (part.uv != null) pm.AddUV(part.uv, baseIndex);
            for (int i = 0; i < part.t.Length; i++) pm.t.Add(baseIndex + part.t[i]);
        }
    }
}
