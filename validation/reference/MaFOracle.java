// DSE audit adapter only. MOEA Framework 5.1 remains an external LGPL-3.0-or-later dependency.
// Source commit and distribution hashes are recorded in reports/validation/reference_sources.json.
package org.moeaframework.problem.MaF;

import java.io.*;
import java.nio.file.*;
import java.util.*;
import org.apache.commons.math3.geometry.euclidean.twod.Vector2D;
import org.moeaframework.core.Solution;
import org.moeaframework.core.variable.RealVariable;
import org.moeaframework.problem.Problem;
import org.moeaframework.problem.WFG.WFG3;

public class MaFOracle {
    public static void main(String[] args) throws Exception {
        Locale.setDefault(Locale.ROOT);
        String name = args[0];
        Problem problem = switch (name) {
            case "maf6" -> new MaF6(8);
            case "maf8" -> new MaF8(8);
            case "maf9" -> new MaF9(8);
            case "maf13" -> new MaF13(8);
            case "wfg3" -> new WFG3(14,10,8);
            default -> throw new IllegalArgumentException(name);
        };
        try (BufferedReader reader = Files.newBufferedReader(Path.of(args[1]));
             PrintWriter writer = new PrintWriter(Files.newBufferedWriter(Path.of(args[2])))) {
            String line;
            while ((line = reader.readLine()) != null) {
                double[] x = Arrays.stream(line.split(",")).mapToDouble(Double::parseDouble).toArray();
                Solution s = problem.newSolution();
                RealVariable.setReal(s,x);
                boolean invalid = false;
                double[] f;
                if (problem instanceof MaF9 p) {
                    Vector2D point = new Vector2D(x);
                    invalid = p.isInvalid(point);
                    if (!invalid) {
                        p.evaluate(s);
                        f = s.getObjectiveValues();
                    } else {
                        // Inspect raw distances without invoking the reference's stochastic repair.
                        f = new double[8];
                        for (int i=0;i<8;i++) f[i]=p.polygon.getLine(i).distance(point);
                    }
                } else {
                    problem.evaluate(s);
                    f = s.getObjectiveValues();
                }
                writer.print(invalid ? "1" : "0");
                for (double value:f) writer.print(","+Double.toString(value));
                writer.println();
            }
        }
        problem.close();
    }
}
