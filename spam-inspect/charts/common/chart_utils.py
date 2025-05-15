import matplotlib.pyplot as plt
import numpy as np
from typing import List, Dict, Tuple, Optional, Any
import pandas as pd

# Standard color palette for consistent visualization
COLORS = {
    # Primary colors for main series
    'primary_blue': '#1f77b4',
    'primary_orange': '#ff7f0e',
    'primary_green': '#2ca02c',
    'primary_red': '#d62728',
    'primary_purple': '#9467bd',
    'primary_brown': '#8c564b',
    'primary_pink': '#e377c2',
    'primary_gray': '#7f7f7f',
    'primary_olive': '#bcbd22',
    'primary_cyan': '#17becf',
    
    # Semantic colors
    'bot': '#ff7f0e',      # Orange for bot-related metrics
    'spam': '#d62728',     # Red for spam-related metrics
    'normal': '#1f77b4',   # Blue for normal transaction metrics
    'fees': '#9467bd',     # Purple for fee-related metrics
    'gas': '#da2b4c',      # Light red for gas-related metrics
    'base_fee': '#e377c2', # Pink for base fee
    'da': '#17becf',       # Cyan blue for DA size
    'fullness': '#2ca02c', # Green for block fullness
    
    # Highlight and reference colors
    'reference_line': '#d62728',  # Red for reference lines
    'highlight': '#ffff00',       # Yellow for highlights
    'annotation': '#7f7f7f',      # Gray for annotations
    
    # Background and grid colors
    'grid': '#e0e0e0',            # Light gray for grid lines
    'background': '#f8f9fa',      # Very light gray for backgrounds
}

def get_color_cycle():
    """
    Return a list of colors to use for cycling through data series.
    
    Returns:
        List of color hex codes
    """
    return [
        COLORS['primary_blue'],
        COLORS['primary_orange'],
        COLORS['primary_green'],
        COLORS['primary_red'],
        COLORS['primary_purple'],
        COLORS['primary_brown'],
        COLORS['primary_pink'],
        COLORS['primary_gray'],
        COLORS['primary_olive'],
        COLORS['primary_cyan']
    ]

def apply_chart_style():
    """
    Apply a consistent, clean style to matplotlib charts.
    
    This sets up a modern, readable style for all charts in the project.
    """
    plt.style.use('seaborn-v0_8-whitegrid')
    plt.rcParams.update({
        'font.size': 12,
        'axes.titlesize': 16,
        'axes.labelsize': 14,
        'xtick.labelsize': 12,
        'ytick.labelsize': 12,
        'lines.linewidth': 2.5,
        'figure.figsize': (12, 8),
        'axes.grid': True,
        'grid.alpha': 0.3,
        'grid.linestyle': '--',
        'axes.prop_cycle': plt.cycler('color', get_color_cycle()),
    })

def create_figure(figsize: Tuple[int, int] = (12, 8)) -> Tuple[plt.Figure, plt.Axes]:
    """
    Create a figure with the project's standard style.
    
    Args:
        figsize: Optional tuple specifying figure dimensions (width, height) in inches
        
    Returns:
        Tuple of (figure, axes)
    """
    apply_chart_style()
    fig, ax = plt.subplots(figsize=figsize)
    return fig, ax

def add_block_range_info(fig: plt.Figure, min_block: int, max_block: int, 
                         window_size: Optional[int] = None, position: str = 'bottom'):
    """
    Add block range and window size information to the figure.
    
    Args:
        fig: Matplotlib figure object
        min_block: Minimum block number
        max_block: Maximum block number
        window_size: Optional moving average window size
        position: Where to place the info ('bottom' or 'top')
    """
    y_pos = 0.01 if position == 'bottom' else 0.99
    va = 'bottom' if position == 'bottom' else 'top'
    
    # Add block range info
    fig.text(0.98, y_pos, f"Block range: {min_block:,} - {max_block:,}", 
             fontsize=8, color='gray', ha='right', va=va)
    
    # Add moving average window info if provided
    if window_size is not None:
        fig.text(0.02, y_pos, f"Moving average window: {window_size} blocks", 
                 fontsize=8, color='gray', ha='left', va=va)

def add_correlation_info(fig: plt.Figure, data, x_col: str = None, y_col: str = None, 
                        position: Tuple[float, float] = (0.30, 0.02),
                        fontsize: int = 9, title: str = "Correlations:"):
    """
    Add correlation information to the figure.
    
    This function supports two formats:
    1. Passing a DataFrame and column names: add_correlation_info(fig, df, 'col1', 'col2')
    2. Passing a list of correlation tuples: add_correlation_info(fig, [('Name1', 'Name2', corr_value), ...])
    
    Args:
        fig: Matplotlib figure object
        data: Either a DataFrame or a list of correlation tuples (name1, name2, corr_value)
        x_col: Column name for x variable (only used if data is DataFrame)
        y_col: Column name for y variable (only used if data is DataFrame)
        position: (x, y) position in figure coordinates
        fontsize: Font size for the text
        title: Title for the correlation information
    """
    # Determine if we're using a DataFrame or correlation list
    if isinstance(data, pd.DataFrame) and x_col is not None and y_col is not None:
        # Format 1: DataFrame with column names
        corr_value = data[x_col].corr(data[y_col])
        correlations = [(x_col, y_col, corr_value)]
    elif isinstance(data, list) and all(isinstance(item, tuple) and len(item) == 3 for item in data):
        # Format 2: List of correlation tuples
        correlations = data
    else:
        # Invalid format
        raise ValueError("Invalid data format for add_correlation_info. Must be either DataFrame with column names or list of correlation tuples.")
    
    # Create the correlation text
    corr_text = [title]
    for name1, name2, corr in correlations:
        # Format the names to be more readable
        name1 = name1.replace('_', ' ').title()
        name2 = name2.replace('_', ' ').title()
        corr_text.append(f"{name1} vs {name2}: {corr:.3f}")
    
    # Join all lines with newlines
    full_text = '\n'.join(corr_text)
    
    # Add the text box
    add_text_box(fig, full_text, position, fontsize=fontsize)

def create_twin_axes(ax: plt.Axes, ylabel: str, color: str) -> plt.Axes:
    """
    Create a twin axis with proper styling.
    
    Args:
        ax: The primary matplotlib axes
        ylabel: Label for the secondary y-axis
        color: Color for the secondary axis
        
    Returns:
        The secondary axes object
    """
    ax2 = ax.twinx()
    ax2.set_ylabel(ylabel, fontsize=12, color=color)
    ax2.tick_params(axis='y', labelcolor=color)
    return ax2

def create_offset_twin_axes(ax: plt.Axes, ylabel: str, color: str, offset: int = 60) -> plt.Axes:
    """
    Create a twin axis with an offset for a third y-axis.
    
    Args:
        ax: The primary matplotlib axes
        ylabel: Label for the third y-axis
        color: Color for the third axis
        offset: Offset in points
        
    Returns:
        The third axes object
    """
    ax3 = ax.twinx()
    ax3.spines['right'].set_position(('outward', offset))
    ax3.set_ylabel(ylabel, fontsize=12, color=color)
    ax3.tick_params(axis='y', labelcolor=color)
    return ax3

def plot_with_scatter_and_ma(ax: plt.Axes, df: pd.DataFrame, 
                            x_col: str, y_col: str, ma_col: str,
                            color: str, label: str, alpha: float = 0.2, 
                            scatter_size: int = 15):
    """
    Plot data with both scatter points and a moving average line.
    
    Args:
        ax: Matplotlib axes object
        df: DataFrame containing the data
        x_col: Column name for x-axis values
        y_col: Column name for raw y values (scatter)
        ma_col: Column name for moving average y values (line)
        color: Color for the plot
        label: Label for the legend
        alpha: Alpha transparency for scatter points
        scatter_size: Size of scatter points
    """
    # Plot raw data as scatter points (with low opacity)
    ax.scatter(df[x_col], df[y_col], color=color, alpha=alpha, s=scatter_size, label='_nolegend_')
    
    # Plot moving average as a line
    ax.plot(df[x_col], df[ma_col], color=color, linewidth=2.5, label=label)

def add_horizontal_line(ax: plt.Axes, y_value: float, color: str = None, 
                       linestyle: str = '--', alpha: float = 0.5, label: Optional[str] = None):
    """
    Add a horizontal reference line to the plot.
    
    Args:
        ax: Matplotlib axes object
        y_value: Y-value for the horizontal line
        color: Color for the line (defaults to reference_line color if None)
        linestyle: Line style
        alpha: Alpha transparency
        label: Optional label for the legend
    """
    if color is None:
        color = COLORS['reference_line']
    ax.axhline(y=y_value, color=color, linestyle=linestyle, alpha=alpha, label=label)

def add_vertical_line(ax: plt.Axes, x_value: float, color: str = None, 
                     linestyle: str = '--', alpha: float = 0.5, label: Optional[str] = None):
    """
    Add a vertical reference line to the plot.
    
    Args:
        ax: Matplotlib axes object
        x_value: X-value for the vertical line
        color: Color for the line (defaults to reference_line color if None)
        linestyle: Line style
        alpha: Alpha transparency
        label: Optional label for the legend
    """
    if color is None:
        color = COLORS['reference_line']
    ax.axvline(x=x_value, color=color, linestyle=linestyle, alpha=alpha, label=label)

def highlight_regions(ax: plt.Axes, df: pd.DataFrame, x_col: str, condition_col: str, 
                     threshold: float, color: str = None, alpha: float = 0.15, 
                     linewidth: float = 1.5):
    """
    Highlight regions of the plot where a condition is met.
    
    Args:
        ax: Matplotlib axes object
        df: DataFrame containing the data
        x_col: Column name for x-axis values
        condition_col: Column name to check against threshold
        threshold: Threshold value for highlighting
        color: Color for the highlighting (defaults to reference_line color if None)
        alpha: Alpha transparency
        linewidth: Width of the vertical lines
    """
    if color is None:
        color = COLORS['reference_line']
        
    # Filter the DataFrame to get points meeting the condition
    highlighted_points = df[df[condition_col] >= threshold]
    
    # Add vertical lines for each highlighted point
    for x_value in highlighted_points[x_col]:
        ax.axvline(x=x_value, color=color, alpha=alpha, linewidth=linewidth)
    
    # Return the count of highlighted points for potential annotations
    return len(highlighted_points)

def add_text_box(fig: plt.Figure, text: str, position: Tuple[float, float] = (0.5, 0.95),
                color: str = None, fontsize: int = 9, ha: str = 'center', va: str = 'top',
                bbox_props: Optional[Dict] = None):
    """
    Add a text box with custom styling to the figure.
    
    Args:
        fig: Matplotlib figure object
        text: Text to display
        position: (x, y) position in figure coordinates
        color: Text color (defaults to annotation color if None)
        fontsize: Font size
        ha: Horizontal alignment
        va: Vertical alignment
        bbox_props: Optional dictionary of box properties
    """
    if color is None:
        color = COLORS['annotation']
        
    if bbox_props is None:
        bbox_props = dict(boxstyle="round,pad=0.3", fc="white", ec="gray", alpha=0.8)
    
    fig.text(position[0], position[1], text, fontsize=fontsize, color=color,
             ha=ha, va=va, bbox=bbox_props)

def create_size_legend(ax: plt.Axes, sizes: List[int], scale_factor: float, 
                      title: str = "Bubble Size", loc: str = 'lower right'):
    """
    Create a legend for bubble sizes in scatter plots.
    
    Args:
        ax: Matplotlib axes object
        sizes: List of sizes to include in the legend
        scale_factor: Scaling factor for the bubble sizes
        title: Title for the legend
        loc: Location for the legend
        
    Returns:
        The legend object
    """
    handles = []
    labels = []
    
    for size in sizes:
        handle = plt.scatter([], [], s=scale_factor * np.sqrt(size), 
                            color='gray', alpha=0.5, edgecolors='none')
        handles.append(handle)
        labels.append(f"{size:,}")
    
    legend = ax.legend(handles, labels, title=title, loc=loc,
                      fontsize=10, framealpha=0.9, edgecolor='black')
    
    return legend

def save_figure(fig: plt.Figure, output_path: str, dpi: int = 300):
    """
    Save the figure with standard settings.
    
    Args:
        fig: Matplotlib figure object
        output_path: Path to save the output file
        dpi: Resolution in dots per inch
    """
    try:
        # Skip tight_layout if it's already been applied via subplots_adjust
        if not fig.get_tight_layout():
            try:
                plt.tight_layout()
            except ValueError as e:
                print(f"Warning: Could not apply tight layout: {str(e)}")
                # Continue without tight layout
                pass
        
        # Save with bbox_inches='tight' to ensure everything fits
        fig.savefig(output_path, dpi=dpi, bbox_inches='tight')
    except ValueError as e:
        # If we get a "too large" error, try with more conservative settings
        if "Image size" in str(e) and "too large" in str(e):
            print(f"Warning: Image size too large with tight layout. Using standard layout instead.")
            # Reset layout and try again with standard settings
            plt.rcParams.update({'figure.autolayout': False})
            fig.set_tight_layout(False)
            # Try saving with a fixed figure size and no bbox_inches
            fig.savefig(output_path, dpi=dpi)
        else:
            # If it's a different error, re-raise it
            raise
    finally:
        plt.close(fig)

def add_annotation(ax: plt.Axes, text: str, xy: Tuple[float, float], 
                  xytext: Optional[Tuple[float, float]] = None,
                  color: Optional[str] = None, fontsize: int = 9,
                  ha: str = 'center', va: str = 'center',
                  bbox_props: Optional[Dict] = None,
                  arrowprops: Optional[Dict] = None,
                  xycoords: str = 'data', textcoords: Optional[str] = None):
    """
    Add an annotation to an axes with consistent styling.
    
    Args:
        ax: Matplotlib axes object
        text: Text to display
        xy: (x, y) position to annotate
        xytext: Optional (x, y) position for text (if different from xy)
        color: Text color (defaults to annotation color if None)
        fontsize: Font size
        ha: Horizontal alignment
        va: Vertical alignment
        bbox_props: Optional dictionary of box properties
        arrowprops: Optional dictionary of arrow properties
        xycoords: Coordinate system for xy
        textcoords: Coordinate system for text (defaults to same as xycoords)
    
    Returns:
        The annotation object
    """
    if color is None:
        color = COLORS['annotation']
        
    if bbox_props is None:
        bbox_props = dict(boxstyle="round,pad=0.3", fc="white", ec="gray", alpha=0.8)
    
    if xytext is None:
        xytext = xy
        
    if textcoords is None:
        textcoords = xycoords
        
    # Default arrow properties if an arrow is needed (when xytext != xy)
    if arrowprops is None and xytext != xy:
        arrowprops = dict(arrowstyle="->", connectionstyle="arc3,rad=.2", color=color)
    
    # Create the annotation
    annotation = ax.annotate(
        text, 
        xy=xy, 
        xytext=xytext,
        xycoords=xycoords, 
        textcoords=textcoords,
        color=color,
        fontsize=fontsize,
        ha=ha, 
        va=va,
        bbox=bbox_props,
        arrowprops=arrowprops
    )
    
    return annotation

def add_data_point_annotation(ax: plt.Axes, x: float, y: float, text: str, 
                             offset: Tuple[float, float] = (10, 10),
                             color: Optional[str] = None, fontsize: int = 9,
                             ha: str = 'left', va: str = 'bottom',
                             bbox_props: Optional[Dict] = None,
                             arrowprops: Optional[Dict] = None):
    """
    Add an annotation to a specific data point with an arrow.
    
    Args:
        ax: Matplotlib axes object
        x: x-coordinate of the data point
        y: y-coordinate of the data point
        text: Text to display
        offset: (dx, dy) offset in points for the text position
        color: Text color (defaults to annotation color if None)
        fontsize: Font size
        ha: Horizontal alignment
        va: Vertical alignment
        bbox_props: Optional dictionary of box properties
        arrowprops: Optional dictionary of arrow properties
    
    Returns:
        The annotation object
    """
    return add_annotation(
        ax=ax,
        text=text,
        xy=(x, y),
        xytext=(x + offset[0], y + offset[1]),
        color=color,
        fontsize=fontsize,
        ha=ha,
        va=va,
        bbox_props=bbox_props,
        arrowprops=arrowprops,
        textcoords='offset points'
    )

def add_axes_annotation(ax: plt.Axes, text: str, position: Tuple[float, float] = (0.05, 0.95),
                       color: Optional[str] = None, fontsize: int = 9,
                       ha: str = 'left', va: str = 'top',
                       bbox_props: Optional[Dict] = None):
    """
    Add an annotation at a specific position in axes coordinates.
    
    Args:
        ax: Matplotlib axes object
        text: Text to display
        position: (x, y) position in axes coordinates (0-1)
        color: Text color (defaults to annotation color if None)
        fontsize: Font size
        ha: Horizontal alignment
        va: Vertical alignment
        bbox_props: Optional dictionary of box properties
    
    Returns:
        The annotation object
    """
    return add_annotation(
        ax=ax,
        text=text,
        xy=position,
        color=color,
        fontsize=fontsize,
        ha=ha,
        va=va,
        bbox_props=bbox_props,
        xycoords='axes fraction'
    )
