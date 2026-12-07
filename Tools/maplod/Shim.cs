using System;
namespace UnityEngine {
public struct Vector3 : IEquatable<Vector3> {
 public float x,y,z; public Vector3(float a,float b,float c){x=a;y=b;z=c;}
 public static Vector3 operator+(Vector3 a,Vector3 b)=>new Vector3(a.x+b.x,a.y+b.y,a.z+b.z);
 public static Vector3 operator-(Vector3 a,Vector3 b)=>new Vector3(a.x-b.x,a.y-b.y,a.z-b.z);
 public static Vector3 operator*(Vector3 a,float k)=>new Vector3(a.x*k,a.y*k,a.z*k);
 public static Vector3 operator/(Vector3 a,float k)=>new Vector3(a.x/k,a.y/k,a.z/k);
 public static float Dot(Vector3 a,Vector3 b)=>a.x*b.x+a.y*b.y+a.z*b.z;
 public static Vector3 Cross(Vector3 a,Vector3 b)=>new Vector3(a.y*b.z-a.z*b.y,a.z*b.x-a.x*b.z,a.x*b.y-a.y*b.x);
 public float sqrMagnitude=>x*x+y*y+z*z; public float magnitude=>(float)Math.Sqrt(sqrMagnitude);
 public Vector3 normalized{get{var m=magnitude; return m>1e-5f? this/m : new Vector3(0,0,0);}}
 public bool Equals(Vector3 o)=>x==o.x&&y==o.y&&z==o.z; public override int GetHashCode()=>HashCode.Combine(x,y,z);
}
public static class Mathf { public static float Sqrt(float f)=>(float)Math.Sqrt(f); public static float Max(float a,float b)=>Math.Max(a,b); public static int Max(int a,int b)=>Math.Max(a,b); public static int RoundToInt(float f)=>(int)Math.Round(f);}
}
