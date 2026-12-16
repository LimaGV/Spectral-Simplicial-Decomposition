import java.io.*;
import java.util.*;

/** Independent, model-free Pareto certificate and IGD+ formula in Java.
 * No moocore, pymoo or MOEA Framework code is used here.
 */
public class HistoryOracle {
    static int m;
    static double[][] points;
    static class Key {
        final double[] v;
        Key(double[] source) {
            v=source.clone();
            for(int j=0;j<v.length;j++) if(v[j]==0.) v[j]=0.;
        }
        public int hashCode() { return Arrays.hashCode(v); }
        public boolean equals(Object o) { return o instanceof Key && Arrays.equals(v,((Key)o).v); }
    }
    static class Node {
        int from,to;
        double[] lo,hi;
        Node left,right;
        Node(int a,int b) {
            from=a;to=b;lo=new double[m];hi=new double[m];
            Arrays.fill(lo,Double.POSITIVE_INFINITY);Arrays.fill(hi,Double.NEGATIVE_INFINITY);
            for(int i=a;i<b;i++) for(int j=0;j<m;j++) {
                lo[j]=Math.min(lo[j],points[i][j]);hi[j]=Math.max(hi[j],points[i][j]);
            }
            if(b-a>32) {
                int axis=0;
                for(int j=1;j<m;j++) if(hi[j]-lo[j]>hi[axis]-lo[axis]) axis=j;
                final int split=axis;
                Arrays.sort(points,a,b,Comparator.comparingDouble(v->v[split]));
                int mid=(a+b)/2;
                left=new Node(a,mid);right=new Node(mid,b);
            }
        }
    }
    static boolean dominated(Node node,double[] query) {
        boolean boxInside=true,someStrict=false;
        for(int j=0;j<m;j++) {
            if(node.lo[j]>query[j]) return false;
            if(node.hi[j]>query[j]) boxInside=false;
            if(node.lo[j]<query[j]) someStrict=true;
        }
        if(boxInside && someStrict) return true;
        if(node.left!=null) return dominated(node.left,query)||dominated(node.right,query);
        for(int i=node.from;i<node.to;i++) {
            boolean all=true,strict=false;
            for(int j=0;j<m;j++) {
                if(points[i][j]>query[j]) { all=false;break; }
                if(points[i][j]<query[j]) strict=true;
            }
            if(all && strict) return true;
        }
        return false;
    }
    static double lower(Node node,double[] ref,double[] scale) {
        double sum=0.;
        for(int j=0;j<m;j++) if(node.lo[j]>ref[j]) {
            double v=(node.lo[j]-ref[j])/scale[j];sum+=v*v;
        }
        return sum;
    }
    static double nearest(Node node,double[] ref,double[] scale,double best) {
        if(lower(node,ref,scale)>=best) return best;
        if(node.left!=null) {
            Node first=node.left,second=node.right;
            if(lower(first,ref,scale)>lower(second,ref,scale)) { Node t=first;first=second;second=t; }
            best=nearest(first,ref,scale,best);
            if(best>0.) best=nearest(second,ref,scale,best);
            return best;
        }
        for(int i=node.from;i<node.to;i++) {
            double sum=0.;
            for(int j=0;j<m;j++) {
                double v=(points[i][j]-ref[j])/scale[j];
                if(v>0.) sum+=v*v;
                if(sum>=best) break;
            }
            if(sum<best) best=sum;
        }
        return best;
    }
    static double[] row(String line) {
        StringTokenizer t=new StringTokenizer(line);
        double[] v=new double[m];
        for(int j=0;j<m;j++) v[j]=Double.parseDouble(t.nextToken());
        return v;
    }
    public static void main(String[] args) throws Exception {
        BufferedReader input=new BufferedReader(new InputStreamReader(System.in));
        String line;
        while((line=input.readLine())!=null && !line.equals("quit")) {
            long start=System.nanoTime();
            String[] h=line.split(" ");
            int n=Integer.parseInt(h[0]);m=Integer.parseInt(h[1]);
            int q=Integer.parseInt(h[2]),r=Integer.parseInt(h[3]);
            if(n<1) throw new IllegalArgumentException("Positive candidate set required");
            double[] scale=row(input.readLine());
            points=new double[n][];
            Set<Key> unique=new HashSet<>();
            for(int i=0;i<n;i++) { points[i]=row(input.readLine());unique.add(new Key(points[i])); }
            Node root=new Node(0,n);
            int self=0,bad=0,dom=0;
            for(double[] p:points) if(dominated(root,p)) self++;
            for(int i=0;i<q;i++) {
                double[] p=row(input.readLine());
                if(dominated(root,p)) dom++;
                else if(!unique.contains(new Key(p))) bad++;
            }
            double sum=0.,correction=0.;
            for(int i=0;i<r;i++) {
                double value=Math.sqrt(nearest(root,row(input.readLine()),scale,Double.POSITIVE_INFINITY));
                double adjusted=value-correction,next=sum+adjusted;
                correction=(next-sum)-adjusted;sum=next;
            }
            System.out.println((r>0?sum/r:-1.)+" "+self+" "+bad+" "+dom+" "+unique.size()+" "+
                               ((System.nanoTime()-start)/1e9));
            System.out.flush();
        }
    }
}
