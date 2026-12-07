using System;
using System.Collections.Generic;
using System.IO;
using UnityEngine;
using RobotArena;

// Reads meshes written by make_lods.py (int vc, int ic, float3 x vc, int x ic), writes for each
// the simplified levels: int levels, then per level float error, int ic, int x ic (original vertex indices).
static class Program
{
    static void Main(string[] args)
    {
        var keeps = new[] { 0.4f, 0.15f, 0.06f };
        foreach (var f in args)
        {
            var br = new BinaryReader(File.OpenRead(f));
            int nv = br.ReadInt32(), ni = br.ReadInt32();
            var v = new Vector3[nv];
            for (int i = 0; i < nv; i++) v[i] = new Vector3(br.ReadSingle(), br.ReadSingle(), br.ReadSingle());
            var idx = new int[ni];
            for (int i = 0; i < ni; i++) idx[i] = br.ReadInt32();
            br.Close();
            var levels = new List<(float err, int[] tris)>();
            foreach (var k in keeps)
            {
                if (!MapSimplify.Reduce(v, idx, k, out var t, out var rep, out float e)) continue;
                var outI = new int[t.Count];
                for (int i = 0; i < t.Count; i++) outI[i] = rep[t[i]];
                levels.Add((e, outI));
            }
            using var bw = new BinaryWriter(File.Create(f + ".lod"));
            bw.Write(levels.Count);
            foreach (var (err, tris) in levels)
            {
                bw.Write(err);
                bw.Write(tris.Length);
                foreach (var i in tris) bw.Write(i);
            }
            Console.WriteLine(Path.GetFileName(f) + ": " + string.Join(", ", levels.ConvertAll(l => (l.tris.Length / 3) + " tris @ " + l.err.ToString("0.000") + " m")) + " (of " + ni / 3 + ")");
        }
    }
}
