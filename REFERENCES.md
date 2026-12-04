# References

1. C. Y. Lee, "An Algorithm for Path Connections and Its Applications,"
   IRE Transactions on Electronic Computers, EC-10(3), pp. 346-365, 1961.
   DOI: https://doi.org/10.1109/TEC.1961.5219222
   Author paper: https://janders.eecg.toronto.edu/1387/readings/lee.pdf

2. P. E. Hart, N. J. Nilsson, and B. Raphael, "A Formal Basis for the Heuristic
   Determination of Minimum Cost Paths," IEEE Transactions on Systems Science
   and Cybernetics, 4(2), pp. 100-107, 1968.
   DOI: https://doi.org/10.1109/TSSC.1968.300136
   Author-hosted paper: https://ai.stanford.edu/~nilsson/OnlinePubs-Nils/PublishedPapers/astar.pdf

3. F. O. Hadlock, "A Shortest Path Algorithm for Grid Graphs,"
   Networks, 7(4), pp. 323-334, 1977.
   DOI: https://doi.org/10.1002/net.3230070404
   Publisher: https://onlinelibrary.wiley.com/doi/abs/10.1002/net.3230070404

4. H. Zhou, Northwestern University EECS 357, Lecture 6, "Maze Router: Lee
   Algorithm," course notes, accessed December 4, 2026.
   https://users.eecs.northwestern.edu/~haizhou/357/lec6.pdf

Lee supplies the search-and-trace approach. The implementation uses Dijkstra's
priority queue because vias and wires have different costs. Hart et al. supply
the heuristic-search framework. Hadlock's direction-based grid method is
discussed as another published approach. Layer and diagonal experiments are
explicit changes to this project's model rather than claims to implement those
papers in full.
