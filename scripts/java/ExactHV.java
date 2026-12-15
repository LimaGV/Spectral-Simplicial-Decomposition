import java.io.*;
import java.util.*;
import java.lang.management.ManagementFactory;
import org.moeaframework.problem.AbstractProblem;
import org.moeaframework.core.Solution;
import org.moeaframework.core.population.NondominatedPopulation;
import org.moeaframework.core.indicator.WFGHypervolume;

public class ExactHV {
    static class Archive extends NondominatedPopulation {
        public void insert(Solution s) { forceAddWithoutCheck(s); }
    }
    static double[] row(String line) {
        String[] values=line.trim().split("\\s+");
        double[] result=new double[values.length];
        for (int i=0;i<values.length;i++) result[i]=Double.parseDouble(values[i]);
        return result;
    }
    public static void main(String[] args) throws Exception {
        var bean=(com.sun.management.OperatingSystemMXBean) ManagementFactory.getOperatingSystemMXBean();
        BufferedReader input=new BufferedReader(new InputStreamReader(System.in));
        String line;
        while ((line=input.readLine())!=null) {
            if (line.equals("quit")) break;
            String[] header=line.split(" ");
            int n=Integer.parseInt(header[0]),m=Integer.parseInt(header[1]);
            double[] ref=row(input.readLine());
            Archive points=new Archive();
            for (int i=0;i<n;i++) {
                Solution s=new Solution(0,m);s.setObjectiveValues(row(input.readLine()));points.insert(s);
            }
            AbstractProblem dimensions=new AbstractProblem(0,m) {
                public void evaluate(Solution s) { throw new AssertionError("No model evaluation permitted"); }
                public Solution newSolution() { return new Solution(0,m); }
            };
            double hv=new WFGHypervolume(dimensions,ref).evaluate(points);
            long cpu=bean.getProcessCpuTime();
            long peak=0;
            for(var pool:ManagementFactory.getMemoryPoolMXBeans()) peak+=pool.getPeakUsage().getUsed();
            System.out.println(Double.toString(hv)+" "+cpu+" "+peak+" "+ProcessHandle.current().pid());
            System.out.flush();
        }
    }
}
